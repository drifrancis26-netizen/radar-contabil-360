# v3.0.218 — Encontro de notas MV × XML

**Problema.** Hospitais com SoulMV registram as notas de entrada no MV, mas o relatório do MV não descreve produtos nem serviços. O XML (SIEG) descreve, mas traz também notas que a empresa não provisiona. Gerar as duas provisões duplica; gerar só o XML provisiona notas que não estão no MV.

**Solução (universal, por empresa, desligada por padrão).** Opção `_so_mv` na configuração de provisões (`notas_mv_cfg_v353.impostos`), rota `POST /api/v22/company/{cid}/notas-xml/so-mv {"ativo": bool}`.
- `provisao_xml_v356.indice_mv` / `par_no_mv`: par da nota por (número, 1ª palavra do fornecedor) ou (número, total).
- `_notas`: com a opção, nota sem par → `ignorada` com motivo; par já exportado pelo MV → `ignorada`; com par → setor do MV e `n['mv']` com o lançamento do MV. `incluir` vence.
- `notas_mv_v353.marcar_via_xml`: nota do MV com XML → `via_xml`; `lancamentos` devolve `VIA_XML`; `resumo` não conta como pendência; o TXT do MV pula e informa `X-DMF-Pelo-Xml`.
- Tela: seletor `mvSoMv` na aba XML e "MV lanç. N" na nota.

**Testes.** `integrated_tests/test_v3218_encontro_mv_xml.py` (5 casos). Rodar a suíte completa no repositório antes de publicar.
