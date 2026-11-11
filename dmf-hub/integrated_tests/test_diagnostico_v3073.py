"""v3.0.73 — envio de arquivo que dá erro fica registrado, com cópia do envio, sem alterar a resposta."""
import asyncio
import json

import diagnostico_v3073 as DG


def _rodar(app, corpo, tmp_path, monkeypatch, path='/api/v8/company/company_1/upload'):
    monkeypatch.setattr(DG, 'pasta', lambda: (tmp_path / 'arquivos').mkdir(exist_ok=True) or tmp_path)
    import layouts_fila_v374 as LF
    monkeypatch.setattr(LF, 'pasta', lambda: (tmp_path / 'fila').mkdir(exist_ok=True) or tmp_path / 'fila')
    monkeypatch.setattr(DG, '_usuario', lambda scope: 'ana@x.com')
    enviados, msgs = [], [{'type': 'http.request', 'body': corpo[:10], 'more_body': True},
                          {'type': 'http.request', 'body': corpo[10:], 'more_body': False}]

    async def receive():
        return msgs.pop(0)

    async def send(m):
        enviados.append(m)
    scope = {'type': 'http', 'method': 'POST', 'path': path,
             'headers': [(b'content-type', b'multipart/form-data; boundary=x')]}
    asyncio.run(DG.RegistroErros(app)(scope, receive, send))
    return enviados


CORPO = b'--x\r\nContent-Disposition: form-data; name="file"; filename="Financeiro_da_feira.pdf"\r\n\r\n%PDF-1.4 ...\r\n--x--\r\n'


def _app(status, corpo):
    async def app(scope, receive, send):
        while (await receive()).get('more_body'):
            pass
        await send({'type': 'http.response.start', 'status': status, 'headers': []})
        await send({'type': 'http.response.body', 'body': json.dumps(corpo).encode()})
    return app


def test_erro_422_registrado_com_copia(tmp_path, monkeypatch):
    env = _rodar(_app(422, {'detail': 'Gerente MAX: totais impressos não encontrados'}), CORPO, tmp_path, monkeypatch)
    assert env[0]['status'] == 422                                       # resposta intacta
    r = json.loads((tmp_path / 'erros_importacao.jsonl').read_text().splitlines()[0])
    assert r['arquivo'] == 'Financeiro_da_feira.pdf' and r['empresa'] == 'company_1' and r['usuario'] == 'ana@x.com'
    assert 'totais impressos' in r['mensagem'] and (tmp_path / 'arquivos' / r['copia']).read_bytes() == CORPO


def test_200_com_erro_registrado_e_sucesso_nao(tmp_path, monkeypatch):
    _rodar(_app(200, {'arquivo': 'a.pdf', 'erro': 'Layout não reconhecido'}), CORPO, tmp_path, monkeypatch)
    _rodar(_app(200, {'saved': True}), CORPO, tmp_path, monkeypatch)
    linhas = (tmp_path / 'erros_importacao.jsonl').read_text().splitlines()
    assert len(linhas) == 1 and json.loads(linhas[0])['mensagem'] == 'Layout não reconhecido'


def test_v3074_erro_de_layout_abre_pedido_e_avisa_o_usuario(tmp_path, monkeypatch):
    env = _rodar(_app(422, {'detail': 'PDF não reconhecido. Se for extrato ou financeiro, o agente Leitor pode aprender'}), CORPO,
                 tmp_path, monkeypatch)
    corpo = json.loads(env[1]['body'])
    assert env[0]['status'] == 422 and 'enviado para adaptação' in corpo['detail'] and corpo['pedido_layout'].startswith('L')
    assert dict(env[0]['headers'])[b'content-length'] == str(len(env[1]['body'])).encode()
    ped = json.loads((tmp_path / 'fila' / f"{corpo['pedido_layout']}.json").read_text())
    assert ped['status'] == 'novo' and ped['arquivo'] == 'Financeiro_da_feira.pdf'
    _rodar(_app(422, {'detail': 'PDF não reconhecido.'}), CORPO, tmp_path, monkeypatch)          # tentou de novo: mesmo pedido
    assert len(list((tmp_path / 'fila').glob('L*.json'))) == 1
    env = _rodar(_app(409, {'detail': 'Escolha a conta bancária desta parte'}), CORPO, tmp_path, monkeypatch)
    assert 'pedido_layout' not in json.loads(env[1]['body'])                                     # erro de operação: sem pedido
