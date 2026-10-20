# DMF Contábil Hub v1.0.4 — Base limpa e confronto Santander × Gerente MAX

## Instalação Windows

1. NÃO apague os dados nem a pasta da versão anterior.
2. Extraia o ZIP completo em uma pasta NOVA.
3. Execute `INICIAR_BASE_LIMPA_WINDOWS.bat`.
4. Abra `http://127.0.0.1:8501/workspace` se o navegador não abrir sozinho.
5. A lista de empresas começará vazia. Cadastre a empresa, aprove o plano e depois vincule a conta bancária analítica.

**Dados desta instalação:** `%LOCALAPPDATA%\DMF_Contabil_Hub_LIMPO_v1_0_4` (base independente e persistente). Não utiliza nem elimina dados de `%LOCALAPPDATA%\DMF_Contabil_Hub` ou da base limpa antiga.

## Primeira análise

1. Cadastre sua empresa pelo CNPJ e razão social (nenhuma empresa é pré-incluída).
2. Importe e aprove o Plano de Contas do Domínio; código reduzido da conta é obtido do SEU plano.
3. Motor de Conciliação > Contas bancárias: adicione Santander e confirme agência/conta/código reduzido.
4. Extratos bancários: carregue PDF Santander agosto, selecione a conta, confira a prévia e confirme o hash da importação.
5. Relatórios financeiros: selecione a mesma conta bancária, importe o PDF Gerente MAX de agosto, use **Pré-visualizar** e confirme o vínculo.
6. Confronto e pendências: selecione os dois arquivos, clique **Executar confronto** e percorra Candidatos, Sem correspondência e Ambíguos.

As movimentações do Gerente MAX são títulos/movimentos internos. A equivalência de data, valor e sinal é SOMENTE uma proposta, nunca aprovação contábil. Comprovantes, favorecidos, transferências internas, taxas e pagamentos parciais ainda exigem revisão e documentação.

## Layout PDF homologado nesta versão

**Gerente MAX:** `Extrato de Movimentação Financeira`, com CNPJ, período, CAIXA BANCO, colunas Data/Descrição/Pessoa/Forma Pagto/Crédito/Débito/Saldo. Leitura com posicionamento de coluna em PDF nativo, sem OCR. Localizadores técnicos `GMX-Pxx-Lxxxx` não são números fiscais. O programa exige vínculo manual com a conta cadastrada.

No arquivo agosto/2026 usado **somente nos testes**: 278 movimentações financeiras, total das linhas de créditos R$ 5.977.520,43, débitos R$ 5.977.478,36, saldo R$ 42,07. O total impresso de créditos é R$ 5.977.520,44 — divergência de R$ 0,01, não corrigida. O extrato bancário Santander informa saldo 31/08 de R$ 42,06 — diferença R$ 0,01 para análise.

Foi encontrado em teste **193 candidatos de 240 movimentos bancários**, com igualdade exata de data/valor/sinal e combinação única; não representa 193 pagamentos definitivamente conciliados.

## Qualidade e limites

- Testes desta versão: `pytest -q integrated_tests/test_v104_gerente_max.py` com `DMF_TEST_DOCUMENTS` apontando para os PDFs reais do teste, **não distribuídos**.
- Cenários verificados: leitura Gerente MAX, exatidão em centavos, divergência dos totais impressos, cadastro/base vazia, importação bancária, confirmação de vínculo, bloqueio de importação sem vínculo, confronto 1:1, isolamento por empresa e duplicidade.
- A regressão histórica completa **não foi concluída**; teste no Windows é obrigatório.
- A renderização automática do browser local foi bloqueada pelo ambiente de testes; não se declara inspeção visual integral.
- SIEG REAL não conectado e nenhum lançamento financeiro/contábil automático.
- Acesso somente via loopback; ausência de autenticação multiusuário. Não publicar na internet.

## Proteção de dados

Nenhum extrato ou PDF real foi incluído no ZIP. O aplicativo armazena cópias dos arquivos enviados na pasta da instalação local, fora da pasta do código. Faça backup antes de alterações e mantenha documentos protegidos.
