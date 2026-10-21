# v1.0.9 — Motor contábil: uma ferramenta, contrapartida sugerida e arquivo Domínio

## O que mudou para o usuário
- **Uma ferramenta só**: "Conciliação e lançamentos" (`/conciliar`) substitui o cartão
  antigo "Motor de Conciliação" no workspace. As etapas antigas (folha, comprovantes,
  XML) continuam acessíveis pelo menu lateral, sem alteração.
- **Configuração da empresa do zero, na própria tela** (uma vez, editável), nesta ordem:
  1. empresa · 2. plano de contas · 3. contas bancárias ·
  4. **notas da Domínio** (Acompanhamento de Entradas e de Saídas) — antes das
  contrapartidas, porque é delas que o motor tira quem é cliente e quem é fornecedor ·
  5. contrapartidas padrão: clientes e fornecedores (**conta única** ou **uma conta por
  cliente/fornecedor**) e conta transitória.
  Empresas do grupo e regras **não** são pré-configuradas: elas nascem das sugestões do
  motor depois do confronto (ver "Sugestor").
- **Duas abas**: Lançamentos e Pendências do confronto. Pares extrato × financeiro de
  mesma data e valor, somas no mesmo dia e diferenças de centavos são considerados
  conciliados automaticamente (sem confirmação manual).
- **Lançamentos**: débito, crédito, valor e o motivo de cada movimento. Toda conta é
  editável — inclusive as sugeridas com confiança alta e as já aprovadas. Aprovação em
  lote ou individual, **sem justificativa obrigatória** (o registro de auditoria continua).
- **Sugestor**: (a) "Naturezas que se repetem" agrupa os movimentos sem contrapartida pelo
  histórico (ex.: SALDO FRETE, TARIFA PIX, RECEBIMENTO FRETE, nome da contraparte quando o
  financeiro diz só "transferência"); (b) ao definir ou trocar a conta de um lançamento, abre
  uma janela com os lançamentos parecidos já marcados para receber a mesma conta e a opção
  de salvar uma **regra** (palavras do histórico) ou, para cliente/fornecedor, **a conta
  daquele cliente/fornecedor** para os próximos meses.
- **Lista de contas própria** (substitui a lista nativa do navegador): código em destaque,
  descrição e classificação, navegação por teclado, só contas analíticas.
- **Exportação**: TXT de largura fixa (registros 01/02/03, ver 1.0.9e) e planilha CSV;
  só lançamentos aprovados.

## 1.0.9e — ajustes pedidos no teste
- **Sugestor só oferece o que está sem contrapartida**: lançamentos com conta sugerida pelo
  motor, preenchida ou aprovada não aparecem mais na janela de parecidos.
- **Conta que existe na Domínio mas não no Hub**: quando a aprovação, uma regra ou a
  configuração esbarra em "conta X não existe no Plano de Contas", abre uma janela para
  incluir a conta (código, classificação opcional, descrição) e o trabalho continua na
  mesma tela. Também aparece na lista de contas ao digitar um código inexistente.
  Rota `POST /api/v11/company/{id}/motor/plan/accounts`; tabela aditiva
  `motor_plan_extra_v109` (a conta continua valendo se um plano novo for importado sem ela);
  registro na auditoria (`INCLUIR_CONTA`). Conta sintética existente é recusada.
- **Preencher e aprovar em lote**: caixa de seleção em todos os lançamentos; "Preencher com
  a conta" coloca a mesma conta nos selecionados (sem aprovar, para conferir) e
  "Aprovar selecionados"; "Aprovar todos com conta (n)" aprova de uma vez o que o filtro
  mostra com conta sugerida ou preenchida. Conta digitada fica guardada ao trocar de filtro.
- **Desaprovar**: botão em cada aprovado e "Desaprovar selecionados" no filtro Aprovados.
  Ao desaprovar um, o Hub oferece desaprovar os aprovados com a mesma conta e histórico
  parecido. Desaprovado sai do arquivo e volta para a sugestão do motor (ou para "Sem
  contrapartida"). Não aprovado nunca vai para o arquivo e continua na tela.
- **Arquivo Domínio no leiaute de largura fixa** (`export_dominio_txt.py`), conforme as
  regras técnicas do escritório: 01 (54 posições: empresa 7, CNPJ 14, período, controle 11),
  02 (150: sequência, "X", data, usuário 7, complemento 123), 03 (664: sequência, débito 7,
  crédito 7, valor em centavos 15, 7 espaços, histórico 512, "0000000", 100 espaços).
  CRLF, sem linha vazia, sem registro 99. O arquivo **não é gerado** se
  qualquer validação falhar: tamanho de cada registro, um 03 para cada 02, período, conta
  analítica existente, débito ≠ crédito, valor positivo que cabe em 15 dígitos, total de
  débitos = créditos. Período = primeiro e último dia do extrato.
- **Homologado contra um TXT aceito pela Domínio** (1.761 lançamentos de outra empresa,
  fornecido pelo escritório e não versionado): regerado a partir dos próprios lançamentos,
  3.513 das 3.523 linhas saem idênticas byte a byte; as 10 restantes só diferem porque o
  Hub troca "N°" por "N." (histórico só em ASCII). O modelo fixou os pontos em aberto:
  controle do cabeçalho `N0500000117`, numeração contínua (02=1, 03=2, 02=3…), registro 02
  com "GERENTE" e o resto em branco, código de histórico do 03 em branco e **arquivo sem
  BOM** (as regras escritas pediam BOM; vale o arquivo que importou — a opção com BOM
  continua no passo 1). Histórico em maiúsculas e sem acento, como no modelo.
  Teste opcional: `DMF_TEST_DOCUMENTS/modelo_dominio.txt`.
- **Dados da Domínio no passo 1**: código da empresa (obrigatório para o arquivo; usa o
  cadastrado na v1.0.8 se houver) e, em "Leiaute do arquivo", usuário do 02 (padrão
  GERENTE), controle do cabeçalho, complemento do 02 e numeração dos registros
  (padrão: um número por registro) e codificação (padrão: sem BOM).

## Ordem de decisão do motor (`classifier_v109.py`, função pura)
1. **Transferência**: o mesmo valor sai de uma conta e entra em **outra conta da empresa**
   na mesma data (exige os dois extratos importados) → transitória. O histórico
   "transferência entre contas" sozinho **não** basta.
2. **Cliente / fornecedor**: entrada de quem está nas notas de **saída** → clientes; saída
   para quem está nas notas de **entrada** → fornecedores (o sentido decide quando a mesma
   pessoa é as duas coisas). Nº da nota igual ao documento do financeiro = confiança alta.
   Conta por cliente/fornecedor definida pelo sugestor vence a conta única.
3. **Regra** da empresa: todas as palavras da regra presentes no histórico, respeitando
   entrada/saída.
4. **Pendente**: o operador escolhe a conta; o sugestor oferece repetir e virar regra.

## Desempenho
- Notas da Domínio: leitura das páginas em paralelo (até 4 processos; volta para o
  sequencial em qualquer falha) e retrato leve por página. Entradas (39 páginas):
  15 s → 6 s em 2 núcleos.
- Prévia e salvamento reutilizam a mesma leitura (cache por conteúdo, 20 min): salvar
  notas, extrato e financeiro caiu de segundos para ~0,1 s.

## Resultado com os dados reais de julho (base limpa)
Só com a parametrização (clientes 504, fornecedores 506, transitória 2237), antes de
qualquer regra: 88 de 262 movimentos com contrapartida, 70% do valor. As naturezas que
se repetem (transferências por contraparte, SALDO/ADTO FRETE, RECEBIMENTO DE FRETE,
TARIFA PIX…) resolvem a maior parte do restante com poucas definições, que viram regra.

## Segurança e regras do projeto
- Nada é lançado na Domínio pelo Hub; a sugestão só entra no arquivo após o clique de
  aprovação do operador (`motor_audit_v109`, aditiva).
- Contas validadas contra o plano ativo: inexistente ou sintética é recusada.
- Decimal em todos os valores; isolamento por empresa; tabelas novas e aditivas;
  rotas novas em `/api/v11`.

## Testes
`test_v109_motor.py` (18: inclui leiaute 01/02/03, inclusão de conta e desaprovar), `test_fiscal_dominio.py` (4 + 1 com PDF real via
`DMF_TEST_DOCUMENTS`), `test_v108_residual.py` (9). Suíte: 136 passaram, 28 ignorados.

## Instalação para teste
`00_BASE_LIMPA_v1_0_9_WINDOWS.bat` abre uma base nova
(`%LOCALAPPDATA%\DMF_Contabil_Hub_v1_0_9_BASE_LIMPA`), sem tocar nas bases anteriores.
