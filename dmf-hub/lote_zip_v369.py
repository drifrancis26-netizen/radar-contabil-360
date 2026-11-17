"""v3.0.69: zip no "Importar arquivos do mês".

O zip é aberto aqui e devolvido como arquivos soltos, que seguem o caminho normal da importação em lote (cada um
lido, conferido e ligado à sua conta pelo operador). Dois agrupamentos são feitos antes:
- relatórios "Contas a pagar por plano de contas" → um zip só (lido como pacote de vários meses, v3.0.65);
- duas ou mais partes do extrato da MESMA conta (BB, Banco do Nordeste, Santander) → um zip por conta, que é emendado
  pelo saldo na importação (`extratos_v369.juntar`).
Nada é gravado aqui.
"""
from __future__ import annotations

import base64
import io
import zipfile

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix='/api/v22')
EXT = ('.pdf', '.ofx', '.qfx', '.xlsx', '.xls', '.csv', '.txt', '.htm', '.html')
MAX_ARQUIVOS = 60
MAX_DESCOMPACTADO = 120 * 1024 * 1024


def _arquivos(raw: bytes, nivel: int = 0):
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as e:
        raise ValueError('Zip inválido ou corrompido') from e
    with z:
        todos = [i for i in z.infolist() if not i.is_dir() and not i.filename.startswith('__MACOSX')
                 and not i.filename.rsplit('/', 1)[-1].startswith('.')]
        infos = [i for i in todos if i.filename.lower().endswith(EXT)]
        dentro = [i for i in todos if i.filename.lower().endswith('.zip')]
        if dentro and nivel == 0:            # v3.0.71: zip dentro de zip (um nível): abre também
            if sum(i.file_size for i in dentro + infos) > MAX_DESCOMPACTADO:
                raise ValueError('O zip descompactado passa de 120 MB; separe em mais de um zip')
            fora = [(i.filename.rsplit('/', 1)[-1], z.read(i)) for i in infos]
            for i in dentro:
                fora += _arquivos(z.read(i), 1)
            if not fora:
                raise ValueError('O zip não tem extrato nem relatório (PDF, OFX, planilha ou CSV)')
            if len(fora) > MAX_ARQUIVOS:
                raise ValueError(f'O zip tem {len(fora)} arquivos; o limite é {MAX_ARQUIVOS}')
            return sorted(fora, key=lambda x: x[0])
        if not infos:
            raise ValueError('O zip não tem extrato nem relatório (PDF, OFX, planilha ou CSV)')
        if len(infos) > MAX_ARQUIVOS:
            raise ValueError(f'O zip tem {len(infos)} arquivos; o limite é {MAX_ARQUIVOS}')
        if sum(i.file_size for i in infos) > MAX_DESCOMPACTADO:
            raise ValueError('O zip descompactado passa de 120 MB; separe em mais de um zip')
        return [(i.filename.rsplit('/', 1)[-1], z.read(i)) for i in sorted(infos, key=lambda i: i.filename)]


def _zip(nomes_dados):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in nomes_dados:
            z.writestr(n, d)
    return b.getvalue()


def desempacotar(raw: bytes) -> dict:
    from bancos_v3031 import texto_paginas
    import extratos_v369 as E
    import financeiro_v326 as F
    soltos, contas_pagar, por_conta, avisos = [], [], {}, []
    for pos, (nome, dado) in enumerate(_arquivos(raw)):
        if nome.lower().endswith('.pdf') and dado.lstrip().startswith(b'%PDF-'):
            try:
                ini = '\n'.join(texto_paginas(dado, 1))
            except Exception:
                ini = ''
            if F.eh_contas_pagar(ini):
                contas_pagar.append((nome, dado, pos))
                continue
            try:
                r = E.ler(dado, permitir_incompleto=True) if E.identificar(dado) else None
            except Exception:
                r = None                     # o erro aparece quando o arquivo solto for lido na lista
            if r is not None:
                m = r['metadata']
                chave = (m['bank'], ''.join(c for c in m['account'] if c.isdigit()).lstrip('0'))
                por_conta.setdefault(chave, []).append((nome, dado, m, pos))
                continue
        soltos.append((nome, dado, '', pos))
    for (banco, conta), partes in por_conta.items():
        if len(partes) == 1:
            soltos.append((partes[0][0], partes[0][1], '', partes[0][3]))
            continue
        meses = sorted({p[2]['start'][:7] for p in partes} | {p[2]['end'][:7] for p in partes})
        nome = f'EXTRATO_{banco.replace(" ", "_")}_{conta}_{meses[0]}{"_a_" + meses[-1] if len(meses) > 1 else ""}.zip'
        soltos.append((nome, _zip([(p[0], p[1]) for p in partes]), 'partes', partes[0][3]))
        avisos.append(f'{banco} {conta}: {len(partes)} partes do extrato serão emendadas pelo saldo ({", ".join(p[0] for p in partes)}).')
    if contas_pagar:
        soltos.append(('CONTAS_A_PAGAR.zip' if len(contas_pagar) > 1 else contas_pagar[0][0],
                       _zip([(n, d) for n, d, _ in contas_pagar]) if len(contas_pagar) > 1 else contas_pagar[0][1], 'contas_pagar',
                       contas_pagar[0][2]))
        if len(contas_pagar) > 1:
            avisos.append(f'{len(contas_pagar)} relatórios de contas a pagar ficam juntos (separados por mês de pagamento).')
    soltos.sort(key=lambda x: x[3])                  # na ordem em que estavam no zip
    return {'arquivos': [{'nome': n, 'b64': base64.b64encode(d).decode(), 'grupo': g, 'bytes': len(d)} for n, d, g, _ in soltos],
            'avisos': avisos}


@router.post('/company/{company_id}/lote/desempacotar')
async def rota(company_id: str, req: Request):
    from hub_api import _local
    from hub_setup import multipart, only
    _local(req)
    only(company_id)
    form, up, data = await multipart(req)
    try:
        if data.lstrip().startswith(b'%PDF-'):
            # v3.0.155: extrato em PDF com várias contas (BNB Extrato Consolidado) → uma cópia por conta com movimento
            import asyncio
            import bnb_consolidado_v3155 as BNBC
            partes = await asyncio.to_thread(BNBC.dividir, getattr(up, 'filename', '') or 'extrato.pdf', data)
            if not partes:
                raise HTTPException(422, 'Este PDF não é um extrato com várias contas para separar')
            return {'arquivos': [{'nome': n, 'b64': base64.b64encode(d).decode(), 'grupo': '', 'bytes': len(d)} for n, d in partes],
                    'avisos': [f'O extrato traz {len(partes)} contas com movimento: cada uma virou uma linha.']}
        if not data.startswith(b'PK\x03\x04'):
            raise HTTPException(422, 'Não é um arquivo zip')
        try:
            import asyncio
            return await asyncio.to_thread(desempacotar, data)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
    finally:
        await form.close()
