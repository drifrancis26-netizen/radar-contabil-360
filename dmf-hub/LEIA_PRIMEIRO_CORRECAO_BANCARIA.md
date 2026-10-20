# DMF Hub v1.0.1 — Correção de extratos bancários e base limpa

## Começar com empresas, plano e bancos do zero (SEM apagar dados anteriores)
1. Encerre quaisquer outras versões na porta 8501 (Ctrl+C).
2. Extraia a pasta do ZIP para uma pasta nova.
3. Execute **INICIAR_BASE_LIMPA_WINDOWS.bat** (não o iniciar_windows.bat).
4. Ele utilizará `%LOCALAPPDATA%\DMF_Contabil_Hub_BASE_NOVA_1_0_1`, isolado da base antiga `%LOCALAPPDATA%\DMF_Contabil_Hub`.
5. Cadastre a empresa, importe e aprove seu Plano de Contas, e depois cadastre bancos.
6. Não apague a instalação ou dados anteriores até conferir backup e cadastros.

## Cadastro bancário
Nome do banco e código reduzido Domínio são obrigatórios. COMPE, agência e número da conta são opcionais no **cadastro inicial**, mas **conta identificada e vínculo verificado** são obrigatórios para importar extrato.

Se a conta cadastrada não tiver número, selecione-a, envie um PDF/OFX e clique em 'Ler e validar arquivo'.
O sistema mostra a conta extraída do documento e exige confirmação explícita antes de vincular. Depois disso, apresenta a prévia para confirmação dos movimentos. Não cria lançamentos.
Se a conta cadastrada tiver número diferente, a importação continua bloqueada. Não use números parciais ou código reduzido como número da conta corrente.

## Layouts reconhecidos
- Santander Internet Banking Empresarial (PDF de julho e agosto de 2026, agência/conta no cabeçalho).
- Banco do Brasil Extrato de Conta Corrente (PDF, inclui D/C e estornos).
- OFX com ACCTID e transações; CSV/XLSX estruturados conforme campos esperados.
- Outros PDFs: revisão supervisionada até criar/homologar adaptador específico. Não há leitura segura de TODO PDF bancário do mercado.

A importação arquiva arquivo original, hash e movimentos. Saldos diários não viram transações; reenvio de documento idêntico não duplica importação.

## Segurança
Esta é uma aplicação de uso local para homologação operacional. Não oferece autenticação corporativa, SIEG real ou integração de lançamentos com Domínio. Faça backup e valide o conjunto completo de movimentos.
