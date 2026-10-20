# v1.0.9 — Motor contábil: uma ferramenta, contrapartida sugerida e arquivo Domínio

## O que mudou para o usuário
- **Uma ferramenta só**: "Conciliação e lançamentos" (`/conciliar`) substitui o cartão
  antigo "Motor de Conciliação" no workspace. As etapas antigas (folha, comprovantes,
  XML) continuam acessíveis pelo menu lateral, sem alteração.
- **Configuração da empresa do zero, na própria tela** (feita uma vez, editável):
  1. empresa (CNPJ, razão social, regime) · 2. plano de contas · 3. contas bancárias ·
  4. contrapartidas padrão: clientes e fornecedores (conta única ou analítica) e conta
  transitória · 5. empresas do grupo e contas analíticas por nome/CNPJ ·
  6. regras por histórico.
- **Terceira caixa de arquivos: notas da Domínio** (Acompanhamento de Entradas e de
  Saídas). Leitor `fiscal_dominio.py`: soma das notas conferida com o Total Geral e com
  cada subtotal; divergência acima de 1 centavo bloqueia a importação. Saídas liberado.
- **Aba Lançamentos**: para cada movimento do extrato, débito, crédito, valor e o motivo.
  Filtros (sem contrapartida, confiança alta, a aprovar, aprovados), aprovação em lote
  com justificativa, escolha manual da conta nos pendentes e **criação de regra a partir
  dos movimentos que se repetem** (agrupados pelo histórico do financeiro).
- **Exportação**: arquivo no "Leiaute Domínio Sistemas com Separador" (registros
  0000/6000/6100, data dd/mm/aaaa, valor com vírgula, CP-1252) e planilha CSV. Só entram
  lançamentos aprovados. Ordem do registro 6100 **a homologar**: importe primeiro um
  arquivo com poucos lançamentos no Domínio do escritório.

## Ordem de decisão do motor (`classifier_v109.py`, função pura)
1. **Grupo**: pessoa é empresa do grupo cadastrada (CNPJ no histórico = alta; nome = média)
   → conta própria dela, nunca a transitória.
2. **Transferência**: mesmo valor sai de uma conta e entra em outra da empresa na mesma
   data (alta) ou o financeiro indica "transferência entre contas" (média) → transitória.
3. **Cliente / fornecedor**: entrada de quem está nas notas de **saída** → clientes;
   saída para quem está nas notas de **entrada** → fornecedores. O sentido decide o
   papel quando a mesma pessoa é cliente e fornecedora. Nº da nota igual ao documento do
   financeiro = confiança alta. Exceção analítica cadastrada vence a conta única; no modo
   analítico sem cadastro, fica pendente pedindo a conta.
4. **Regra por histórico** (primeira que combinar, respeitando entrada/saída).
5. **Pendente**: o operador escolhe a conta e pode transformar em regra.

## Resultado com os dados reais de julho (base limpa, configurada pela tela)
Com clientes 504, fornecedores 506, transitória 2237 e Grãos da Terra Transportes como
empresa do grupo (1030), **antes de qualquer regra**: 142 de 262 movimentos com
contrapartida sugerida, 92% do valor movimentado. Cada regra criada a partir dos grupos
(ex.: "SALDO FRETE", "RECEBIMENTO DE FRETE", "TARIFA") resolve o grupo inteiro agora e nos
meses seguintes.

## Segurança e regras do projeto
- Nada é aprovado sozinho; nada é lançado na Domínio pelo Hub: a sugestão só entra no
  arquivo após aprovação humana com justificativa (`motor_audit_v109`, aditiva).
- Contas validadas contra o plano ativo: inexistente ou sintética é recusada.
- Decimal em todos os valores; isolamento por empresa; tabelas novas e aditivas.
- Rotas novas em `/api/v11` (`hub_motor_v109.py`); nenhuma rota anterior alterada.

## Testes
`integrated_tests/test_v109_motor.py` (12) e `test_fiscal_dominio.py` (4 + 1 com PDF real
via `DMF_TEST_DOCUMENTS`). Suíte: 135 passaram, 28 ignorados (PDFs reais externos).

## Instalação para teste
`00_BASE_LIMPA_v1_0_9_WINDOWS.bat` abre o Hub numa base nova
(`%LOCALAPPDATA%\DMF_Contabil_Hub_v1_0_9_BASE_LIMPA`), sem tocar nas bases anteriores.
