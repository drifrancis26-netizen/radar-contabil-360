# v3.0.159 — Segurança dos arquivos da Domínio; Provisões sem erro sem plano de contas

**Nota v3.0.220: CHANGELOG reconstituído em 08/12/2026 a partir de ATUALIZACAO_v3_0_159_LEIA_PRIMEIRO.txt (nota cumulativa de 17/11/2026, branch melhoria/v3019-integracao; difere da nota da v3.0.158 por um único item acrescentado) e de menções "v3.0.158" no código da cópia v3.0.220. Não é o registro original.**

Data da nota original: 17/11/2026. A nota original é cumulativa ("inclui tudo da v3.0.20 até a v3.0.159"); o único item próprio desta versão é o acrescentado em relação à nota da v3.0.158. Não há ZIP da v3.0.159 em aplicados.txt. A v3.0.160 junta-se a esta versão (CHANGELOG_v3_0_160.md: "Junta-se à v3.0.159 (segurança dos arquivos da Domínio, IBS/CBS, auditoria)").

## Novo nesta versão
- Segurança dos arquivos da Domínio: só a tela do Saldovera marca o que foi exportado.
- Provisões sem erro numa empresa ainda sem plano de contas.

## Evidência no código (cópia v3.0.220)
- A marcação de "exportado" com exigência do token da tela (CSRF) está nos mesmos pontos citados na v3.0.158 (`contas_novas_v358.py:166`, `hub_motor_v109.py:1363`, `notas_mv_v353.py:836`, `provisao_xml_v356.py:1401`, `export_consolidado_v3130.py:91`) — os comentários do código atribuem o mecanismo à v3.0.158, e não há comentário "v3.0.159" no código; a atribuição desta versão à segurança dos arquivos da Domínio vem apenas da nota original.
- `hub_motor_v109.py:79`: base nova, sem plano importado ainda (a tela de Provisões dava erro 500).

## Não registrado nas fontes consultadas
- Autores, testes executados e números de validação próprios desta versão: não registrados nas fontes consultadas.
