"""v3.0.74 — Fila de layouts novos: arquivo que o Saldovera não lê vira pedido de adaptação.

Fluxo:
1. Importação falha por layout (diagnostico_v3073) → pedido em <dados>/diagnostico/fila_layouts/<id>.json (status "novo")
   e a mensagem ao usuário diz que foi enviado para adaptação.
2. A rotina de adaptação (fora do Saldovera) lê a fila, escreve o leitor, testa e grava o pacote em
   <instalação>/atualizacao/pendentes/<id>.zip + <id>.json (resumo do que foi conferido); o pedido fica "pronto".
3. O administrador aprova ou recusa aqui (aviso no topo das telas). Sem resposta em 30 minutos, o vigia aplica sozinho.
4. O vigia instala, marca o pedido "aplicado" e o usuário que importou vê o aviso para tentar de novo.
Nada aqui lê ou altera dados contábeis.
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix='/api/v74')
RAIZ = Path(__file__).resolve().parent
PENDENTES = RAIZ / 'atualizacao' / 'pendentes'
AUTO_MIN = 30

# erros que NÃO são layout novo (operação, cadastro, arquivo cortado, campo errado)
_NAO_LAYOUT = re.compile(r'(?i)outro relat[óo]rio|selecione|escolha|cadastre|j[áa] (existe|importad|foi)|duplicad|acima de \d|limite|confirme|'
                         r'outra conta|campo|importe (como|por)|truncad|incomplet|senha|sess[ãa]o|permiss|n[ãa]o encontrad[oa] nesta|'
                         r'baixe (o|de novo)|vazio|nenhuma movimenta[çc][ãa]o no per[íi]odo|zip (s[óo]|com mais)|s[óo] (um|uma) administrador')


def eh_layout(status: int, mensagem: str) -> bool:
    m = mensagem or ''
    if status in (401, 403, 404, 409, 413) or not m.strip():
        return False
    return not _NAO_LAYOUT.search(m)


def pasta() -> Path:
    import hub_api
    p = Path(hub_api.STORE) / 'diagnostico' / 'fila_layouts'
    p.mkdir(parents=True, exist_ok=True)
    return p


def _ler(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except Exception:
        return {}


def _gravar(p: Path, d: dict):
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def criar_pedido(info: dict) -> str:
    """Um pedido por arquivo: o mesmo nome de arquivo com pedido em aberto não abre outro (o usuário tentou de novo)."""
    abertos = ('novo', 'em_analise', 'pronto')
    for p in pasta().glob('L*.json'):
        d = _ler(p)
        if d.get('arquivo') == info.get('arquivo') and d.get('empresa') == info.get('empresa') and d.get('status') in abertos:
            d['tentativas'] = int(d.get('tentativas') or 1) + 1
            d['ultima_tentativa'] = info.get('quando')
            if info.get('copia'):
                d['copia'] = info['copia']
            _gravar(p, d)
            return d['id']
    pid = f'L{datetime.now():%Y%m%d%H%M}{secrets.token_hex(2)}'
    _gravar(pasta() / f'{pid}.json', {'id': pid, 'status': 'novo', 'criado_em': info.get('quando'), 'tentativas': 1,
                                      **{k: info.get(k) for k in ('usuario', 'empresa', 'rota', 'arquivo', 'mensagem', 'copia', 'bytes')}})
    return pid


def _pedidos():
    return sorted((_ler(p) for p in pasta().glob('L*.json')), key=lambda d: d.get('criado_em') or '', reverse=True)


def _pacote(pid):
    meta = PENDENTES / f'{pid}.json'
    return (_ler(meta) | {'tem_pacote': (PENDENTES / f'{pid}.zip').exists()}) if meta.exists() else {}


@router.get('/layouts')
def listar(req: Request):
    import usuarios_v210 as SV
    u = SV.exige(req)
    admin = (not SV.servidor()) or (u or {}).get('papel') == 'admin'
    eu = (u or {}).get('email') or ''
    out = []
    for d in _pedidos()[:50]:
        if not admin and d.get('usuario') != eu:
            continue
        x = {k: d.get(k) for k in ('id', 'status', 'arquivo', 'empresa', 'criado_em', 'tentativas', 'nota', 'aplicado_em')}
        if admin:
            x.update(usuario=d.get('usuario'), mensagem=(d.get('mensagem') or '')[:300], pacote=_pacote(d['id']))
            if d.get('status') == 'pronto' and x['pacote'].get('criado_em'):
                try:
                    falta = AUTO_MIN - (datetime.now() - datetime.fromisoformat(x['pacote']['criado_em'])).total_seconds() / 60
                    x['auto_em_min'] = max(0, int(falta))
                except ValueError:
                    pass
        out.append(x)
    return {'admin': admin, 'pedidos': out}


def _mudar(pid: str, status: str, nota: str = ''):
    if not re.fullmatch(r'L\d{12}[0-9a-f]{4}', pid or ''):
        raise HTTPException(422, 'Pedido inválido')
    p = pasta() / f'{pid}.json'
    d = _ler(p)
    if not d:
        raise HTTPException(404, 'Pedido não encontrado')
    if d.get('status') != 'pronto' or not (PENDENTES / f'{pid}.zip').exists():
        raise HTTPException(409, 'Este pedido não tem atualização pronta para aprovar')
    d['status'] = status
    d[f'{status}_em'] = datetime.now().isoformat(timespec='seconds')
    if nota:
        d['nota'] = nota
    _gravar(p, d)
    return d


@router.post('/layouts/{pid}/aprovar')
def aprovar(pid: str, req: Request):
    """O vigia instala na próxima volta (até 10 s), sem esperar o sistema ficar sem uso."""
    import usuarios_v210 as SV
    u = SV.exige(req, admin=SV.servidor())
    _mudar(pid, 'aprovado')
    (PENDENTES / f'{pid}.aprovado').write_text((u or {}).get('email') or 'local', encoding='utf-8')
    return {'ok': True, 'mensagem': 'Aprovado: a atualização entra em instantes (o sistema fica fora do ar por cerca de 30 segundos).'}


@router.post('/layouts/{pid}/recusar')
async def recusar(pid: str, req: Request):
    import usuarios_v210 as SV
    SV.exige(req, admin=SV.servidor())
    try:
        nota = str((await req.json()).get('nota') or '')[:300]
    except Exception:
        nota = ''
    _mudar(pid, 'recusado', nota)
    (PENDENTES / f'{pid}.recusado').write_text(nota or 'recusado', encoding='utf-8')
    return {'ok': True}
