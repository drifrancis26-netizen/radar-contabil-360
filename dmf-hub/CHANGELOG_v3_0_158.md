# v3.0.158 — Consolidação v3.0.20–v3.0.158; IBS/CBS, auditoria e segurança CSRF

**Nota v3.0.220: CHANGELOG reconstituído em 08/12/2026 a partir de ATUALIZACAO_v3_0_158_LEIA_PRIMEIRO.txt (nota cumulativa de 17/11/2026, branch melhoria/v3019-integracao) e de menções "v3.0.158" no código da cópia v3.0.220. Não é o registro original.**

Data da nota original: 17/11/2026. A nota original é cumulativa ("inclui tudo da v3.0.20 até a v3.0.158"); o item próprio desta versão é o primeiro da lista ("0. (v3.0.158)"). Os itens das versões anteriores constam nos CHANGELOGs próprios de cada versão e não são repetidos aqui. Não há ZIP da v3.0.158 em aplicados.txt.

## Novo nesta versão
- Junta tudo da tarde (Book completo, Comparativo na pasta de entrada, NFS-e única, BNB consolidado) com IBS/CBS pelas tabelas oficiais da Receita e a auditoria: rotas sem erro 500, CSRF, confirmação ao excluir o Razão, importação de XML mais rápida, acessibilidade.
- Após atualizar, reimportar o zip do SIEG do mês em Provisões › XML › Importar XML: as notas já importadas são atualizadas com CFOP, NCM e código do serviço (não duplicam; classificações e o que já foi para a Domínio ficam).

## Evidência no código (cópia v3.0.220)
- `contas_novas_v358.py:166`, `hub_motor_v109.py:1363`, `notas_mv_v353.py:836`, `provisao_xml_v356.py:1401`, `export_consolidado_v3130.py:91`: marcar como "exportado" (contas, notas do MV, notas do XML) exige o token da tela (CSRF) — só a tela do Saldovera marca o que foi exportado.
- `hub_api.py:39`: as tabelas do plano de contas existem desde o início (25 consultas leem `plan_versions`).
- `hub_motor_v109.py:79`: base nova, sem plano importado ainda — a tela de Provisões dava erro 500 (corrigido nesta versão, conforme a nota).

## Não registrado nas fontes consultadas
- Autores, testes executados e números de validação próprios desta versão: não registrados nas fontes consultadas. A validação citada na nota original (suíte automática v3.0.62: 573 testes aprovados) refere-se à v3.0.62, não à v3.0.158.
