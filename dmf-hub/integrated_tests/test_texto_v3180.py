from texto_v3180 import decodificar
import engine


def test_byte_0x90_do_dos_vira_e_acentuado():
    raw = 'CÓDIGO;DESCRIÇÃO\n1;ÉPOCA'.encode('cp850')
    assert b'\x90' in raw and decodificar(raw).endswith('ÉPOCA')
    assert engine._decode_csv(raw).endswith('ÉPOCA')
    assert decodificar('ação'.encode('cp1252')) == 'ação' and decodificar('ação'.encode('utf-8')) == 'ação'
