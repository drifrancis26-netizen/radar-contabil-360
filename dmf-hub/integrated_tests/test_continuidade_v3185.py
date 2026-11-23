"""v3.0.185 — Saldovera no ar sozinho: trava do vigia, decisão da guarda, registro de quedas e aviso por e-mail."""
import json
import xml.dom.minidom
from datetime import datetime, timedelta

import continuidade_v3185 as C
import guarda_saldovera as G

T0 = datetime(2026, 11, 20, 0, 30)


def test_trava_um_vigia_so(tmp_path):
    a = C.Trava(tmp_path / 'vigia.trava')
    assert a.pegar() and C.vigia_vivo(tmp_path)
    b = C.Trava(tmp_path / 'vigia.trava')
    assert b.pegar() is False                   # segundo vigia não abre
    a.soltar()
    assert not C.vigia_vivo(tmp_path) and b.pegar()
    b.soltar()


def test_guarda_decide():
    st = {'pulso': T0.strftime(C._FMT), 'situacao': 'no_ar'}
    agora = T0 + timedelta(hours=10)
    assert G.decidir(True, False, st, None, agora) == 'ok'
    assert G.decidir(False, True, st, None, agora) == 'esperar'                       # vigia vivo, reabrindo o servidor
    assert G.decidir(False, False, st, None, T0 + timedelta(seconds=60)) == 'esperar'  # vigia reiniciando (código 99)
    assert G.decidir(False, False, st, None, agora) == 'abrir'                         # janela fechada / computador reiniciou
    assert G.decidir(False, False, {}, None, agora) == 'abrir'
    parado = dict(st, situacao='parado_pelo_usuario')
    assert G.decidir(False, False, parado, T0 - timedelta(hours=1), agora) == 'parado'  # Ctrl+C: respeita
    assert G.decidir(False, False, parado, T0 + timedelta(hours=2), agora) == 'abrir'   # ...até o computador reiniciar


def test_queda_registrada_com_motivo(tmp_path):
    st = {'pulso': T0.strftime(C._FMT), 'situacao': 'no_ar'}
    volta = datetime(2026, 11, 23, 8, 45)
    q = C.queda_ao_abrir(tmp_path, st, T0 + timedelta(hours=1), volta)
    assert q['minutos'] == int((volta - T0).total_seconds() // 60) and 'reiniciou' in q['motivo']
    q = C.queda_ao_abrir(tmp_path, st, T0 - timedelta(days=1), volta)
    assert 'janela' in q['motivo']
    assert C.queda_ao_abrir(tmp_path, st, None, T0 + timedelta(seconds=60)) is None     # reinício rápido não é queda
    assert C.queda_ao_abrir(tmp_path, {}, None, volta) is None                           # primeira vez: sem pulso anterior
    assert len(C.ler_quedas(tmp_path)) == 2
    s = C.situacao(tmp_path)
    assert s['guarda_ligada'] is False and len(s['quedas']) == 2


def test_aviso_por_email_uma_vez(tmp_path):
    agora = C.agora()
    C.registrar_queda(tmp_path, agora - timedelta(hours=5), agora - timedelta(hours=1), 'o computador desligou ou reiniciou')
    C.registrar_queda(tmp_path, agora - timedelta(minutes=9), agora - timedelta(minutes=4))          # curta: sem e-mail
    C.registrar_queda(tmp_path, agora - timedelta(days=30), agora - timedelta(days=29))              # antiga: sem e-mail
    enviados = []
    assert C.avisar_quedas(tmp_path, ['adm@exemplo.com', 'outro@exemplo.com'], lambda d, a, t: enviados.append((d, a, t)) or (True, '')) == 1
    assert [d for d, _, _ in enviados] == ['adm@exemplo.com', 'outro@exemplo.com']
    assert 'fora do ar por 4 h' in enviados[0][1] and 'reiniciou' in enviados[0][2]
    assert C.avisar_quedas(tmp_path, ['adm@exemplo.com'], lambda *a: (_ for _ in ()).throw(AssertionError)) == 0   # não repete
    assert [q['avisado'] not in (False, None) for q in C.ler_quedas(tmp_path)] == [True, True, True]


def test_falha_de_envio_tenta_de_novo(tmp_path):
    agora = C.agora()
    C.registrar_queda(tmp_path, agora - timedelta(hours=2), agora)
    assert C.avisar_quedas(tmp_path, ['adm@exemplo.com'], lambda *a: (False, 'sem rede')) == 0
    assert C.ler_quedas(tmp_path)[0]['avisado'] is False


def test_guarda_anotada_aparece_ligada(tmp_path):
    (tmp_path / 'guarda.json').write_text(json.dumps({'ultima': C.agora().strftime(C._FMT)}), encoding='utf-8')
    assert C.situacao(tmp_path)['guarda_ligada'] is True
    (tmp_path / C.SEM_AUTO).write_text('x')
    assert C.situacao(tmp_path)['desligada_de_proposito'] is True


def test_xml_da_tarefa_valido():
    x = C.xml_tarefa(r'C:\SALDOVERA\v\.venv\Scripts\pythonw.exe', r'C:\SALDOVERA\v\guarda_saldovera.py', r'C:\SALDOVERA\v',
                     r'ESCRITORIO\joao & maria', T0)
    d = xml.dom.minidom.parseString(x.replace('encoding="UTF-16"', 'encoding="UTF-8"').encode())
    assert d.getElementsByTagName('Interval')[0].firstChild.data == 'PT5M'
    assert d.getElementsByTagName('DisallowStartIfOnBatteries')[0].firstChild.data == 'false'
    assert d.getElementsByTagName('LogonType')[0].firstChild.data == 'InteractiveToken'     # sem senha guardada
    assert 'joao & maria' in d.getElementsByTagName('UserId')[0].firstChild.data


def test_fora_do_windows_nao_cria_tarefa(tmp_path):
    assert C.ligar_se_preciso(tmp_path, lambda *a: None) is False
