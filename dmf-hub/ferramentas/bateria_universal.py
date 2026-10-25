"""Bateria do importador universal (v2.0.1): roda o importador REAL do Saldovera nos 84 casos sintéticos de
tests/fixtures_universais e grava RESULTADOS_IMPORTACAO.json no contrato de LEIA_PRIMEIRO.md.

- IA desligada e base de dados descartável (pasta temporária em DMF_DATA_DIR): nada toca a sua base.
- Para cada caso, simula o que o operador faz na tela: escolhe a empresa e a conta bancária (as do gabarito)
  e envia o arquivo. O resultado é o que o Saldovera decidiria: aceito para prévia, revisão ou bloqueio.
- Não aprova nem lança nada: aprovacoes_automaticas e lancamentos_automaticos são sempre 0.

Uso (a partir de dmf-hub/):
    python ferramentas/bateria_universal.py ../tests/fixtures_universais [saida.json]
    python ../tests/fixtures_universais/FERRAMENTAS/avaliar_resultados.py saida.json
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AQUI))


def preparar_base():
    pasta = tempfile.mkdtemp(prefix='saldovera_bateria_')
    os.environ['DMF_DATA_DIR'] = pasta            # base isolada, apagada pelo sistema
    os.environ.pop('ANTHROPIC_API_KEY', None)      # IA desligada
    return pasta


def status_de(exc):
    import hub_imports as H
    if isinstance(exc, getattr(H, 'RevisaoNecessaria', ())):
        return 'revisao'
    return 'bloqueado'


def executar(caso, base):
    import hub_imports as H
    from bank_adapters import validate_identity
    arq = base / caso['arquivo']
    raw = arq.read_bytes()
    kind = 'bank' if caso['tipo'] == 'bank' else 'finance'
    emp = caso.get('empresa') or {}
    banco = caso.get('banco') or {}
    out = {'arquivo': caso['arquivo'], 'aprovacoes_automaticas': 0, 'lancamentos_automaticos': 0}
    t0 = time.perf_counter()
    try:
        r = H.process(raw, arq.name, kind)
        meta = r.get('metadata') or {}
        cnpj = ''.join(ch for ch in str(emp.get('cnpj') or '') if ch.isdigit())
        nome = str(emp.get('razao_social') or '')
        from hub_api import _meta_agrees            # a mesma conferência de empresa do arquivamento
        _meta_agrees(meta, cnpj, nome, kind)
        vinculo = 'MANUAL'
        if kind == 'bank' and str(meta.get('account') or '').strip():
            ident = validate_identity(meta, (banco.get('nome', ''), banco.get('compe', ''), banco.get('agencia', ''), banco.get('conta', '')), cnpj, nome)
            vinculo = ident['holder']
        sf = meta.get('saldo_final')
        out.update(status='aceito', conta=meta.get('account') or '', vinculo=vinculo,
                   saldo_final=(sf.get('valor') if isinstance(sf, dict) else sf),
                   movimentos=[{'data': x['data'], 'valor': x['valor'], 'referencia': x.get('referencia') or x.get('documento') or '',
                                'descricao': x.get('descricao') or ''} for x in r.get('rows') or []],
                   avisos=meta.get('warnings') or [])
        if out['saldo_final'] is not None:
            out['saldo_final'] = str(out['saldo_final']).replace('.', '').replace(',', '.') if ',' in str(out['saldo_final']) else str(out['saldo_final'])
    except Exception as e:                                   # noqa: BLE001 — a bateria registra qualquer recusa
        det = getattr(e, 'detail', None) or str(e)
        out.update(status=status_de(e), erros=[str(det)[:400]], movimentos=[])
    out['tempo_ms'] = round((time.perf_counter() - t0) * 1000, 1)
    return out


def main():
    base = Path(sys.argv[1] if len(sys.argv) > 1 else AQUI.parent / 'tests' / 'fixtures_universais').resolve()
    saida = Path(sys.argv[2]) if len(sys.argv) > 2 else base / 'RESULTADOS_IMPORTACAO.json'
    pasta = preparar_base()
    casos = json.loads((base / 'GABARITO' / 'gabarito_completo.json').read_text(encoding='utf-8'))['testes']
    res = [executar(c, base) for c in casos]
    saida.write_text(json.dumps({'gerado_por': 'Saldovera ferramentas/bateria_universal.py', 'base_isolada': pasta, 'ia': 'desligada',
                                 'resultados': res}, ensure_ascii=False, indent=1), encoding='utf-8')
    from collections import Counter
    print(Counter(r['status'] for r in res), '→', saida)


if __name__ == '__main__':
    main()
