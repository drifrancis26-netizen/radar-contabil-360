# v3.0.219
- provisao_xml_v356: `meses_servico_mv`; com "só as que estão no MV", NFS-e/CT-e de mês sem nota de serviço no relatório do MV entram pelo XML (aviso na nota).
- Nova rota GET `/notas-xml/fora` (notas fora da provisão com motivo, ajuste e data do ajuste).
- Teste: integrated_tests/test_v3218_encontro_mv_xml.py (6 casos).
