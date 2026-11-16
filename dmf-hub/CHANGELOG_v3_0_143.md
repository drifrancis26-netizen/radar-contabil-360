# v3.0.143 — Pasta de entrada: o Saldovera importa sozinho os relatórios da Domínio

## Como funciona
- Existe uma pasta de entrada, por padrão `entrada` ao lado da pasta da instalação (no escritório:
  `C:\SALDOVERA\Saldovera_ATUAL\entrada`). Também pode ser definida pela variável `DMF_PASTA_ENTRADA`.
- Na Domínio, salve ali o PDF do **Razão** (com ou sem quebra por centro de custo), do **Balancete** ou do relatório
  **Centros de Custos**. Pela Área de Trabalho Remota, compartilhe o disco C: do computador na conexão
  (Mostrar opções › Recursos locais › Mais… › Unidades) e salve em "C em <seu computador>".
- A cada 15 segundos o Saldovera olha a pasta. Quando o arquivo termina de ser gravado, ele:
  - reconhece o relatório pelo título impresso, não pelo nome do arquivo;
  - acha a empresa pelo CNPJ impresso;
  - importa pelo mesmo caminho da importação manual, com as mesmas conferências;
  - move o arquivo para `importados/AAAA-MM-DD/` ou `recusados/`, com um `.motivo.txt` explicando a recusa.
- Num mesmo lote, o cadastro de centros entra antes do Razão. Tudo fica registrado em `entrada/registro.txt`.
- A Controladoria avisa quando algo foi importado e se atualiza sozinha. O painel de centro de custo mostra a pasta e o
  último arquivo.
- Nada é lançado, baixado ou pago: é só leitura de relatório. Rota nova (aditiva): `GET /api/v21/entrada`.

## Testes
- `integrated_tests/test_entrada_v3143.py` (3, PDFs sintéticos). Conferido também com o Razão real de 140 páginas e o
  cadastro de centros (fora do Git), passando pela importação completa: 44 centros, 534 contas, 1.001 lançamentos de
  resultado em 24 centros, mesmos totais por centro da v3.0.141.
- 710 testes nesta máquina, com um substituto mínimo do FastAPI. Rodar a suíte completa no Windows.
