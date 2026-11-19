"""v3.0.180 — painel de importações recusadas e prazo das cópias de arquivos recusados."""
import json
import os
import time
from datetime import datetime, timedelta

import diagnostico_v3073 as DG
import recusas_v3180 as R
from test_sieg_v3164 import cli, CID  # noqa: F401


def test_agrupa_por_causa_e_apaga_copias_velhas(cli):
    c, h, mp = cli
    p = DG.pasta()
    agora = datetime.now()
    linhas = [
        {'quando': (agora - timedelta(days=1)).isoformat(timespec='seconds'), 'empresa': CID, 'usuario': 'ana@x', 'arquivo': 'a.pdf',
         'mensagem': 'Conta diferente: o extrato identifica 1, mas o cadastro selecionado é 2.'},
        {'quando': (agora - timedelta(days=2)).isoformat(timespec='seconds'), 'empresa': CID, 'usuario': 'ana@x', 'arquivo': 'b.pdf',
         'mensagem': json.dumps({'codigo': 'dados', 'mensagem': 'Santander Empresas: 1 linha com colunas ambíguas; leitura bloqueada.'})},
        {'quando': (agora - timedelta(days=90)).isoformat(timespec='seconds'), 'empresa': CID, 'mensagem': 'velha'},
    ]
    (p / 'erros_importacao.jsonl').write_text('\n'.join(json.dumps(x) for x in linhas) + '\nlixo\n', encoding='utf-8')
    assert c.get('/api/v3180/recusas').status_code == 200          # modo local: administrador
    r = R.resumo(30)
    assert r['total'] == 2 and {x['causa'] for x in r['causas']} == {'Conta do extrato diferente do cadastro', 'Leitor não entendeu o arquivo'}
    assert r['usuarios'] == [{'usuario': 'ana@x', 'vezes': 2}] and r['ultimas'][0]['arquivo'] == 'a.pdf'
    velha, nova = p / 'arquivos' / 'v.multipart', p / 'arquivos' / 'n.multipart'
    velha.write_bytes(b'x'); nova.write_bytes(b'y')
    t = time.time() - 31 * 86400
    os.utime(velha, (t, t))
    assert DG.limpar_antigos(p) == 1 and not velha.exists() and nova.exists()
