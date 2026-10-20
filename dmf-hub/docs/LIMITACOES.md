# Limitações e itens de homologação

Esta entrega é **1.0 RC1**, candidata para homologação, e não certificação de fechamento contábil.

## Confirmado nesta rodada

- Extrato Santander IBPJ fornecido: 240 movimentos, 21 saldos diários separados, movimento líquido R$ 42,06, competência agosto/2026, agência 1788, conta 130024260.
- Plano fornecido: 350 contas, 244 analíticas; reduzido 9 corresponde ao Santander.
- Balancete fornecido: 252 linhas contábeis extraídas, equações de saldo conferidas, nenhuma linha rejeitada no adaptador ajustado. 25 códigos/classificações não correspondem à versão de plano fornecida; são pendências reais de compatibilidade, não contas inventadas.
- Comparativo fornecido: janeiro a agosto de 2026. A cobertura do arquivo é de receitas; não há informação suficiente nele para desenhar evolução de custos/despesas de toda a empresa.

## Ainda requer homologação

1. **Windows:** BAT revisado, diagnóstico preservado, dependências e aplicação exercitadas em Linux/Python 3.12. Não foi possível executar Windows nativo neste ambiente.
2. **Erro bancário original:** não havia banco operacional no ZIP. O leitor original já extraía a conta corretamente no PDF recebido. Não é comprovado que o erro original foi causado por zeros ou pontuação; a nova validação e a mensagem detalhada ajudam a identificar o cadastro divergente sem liberar outra conta.
3. **Titular:** o Santander fornecido não apresenta CNPJ do titular no cabeçalho. A identificação é por nome normalizado exato, banco, agência e conta, com conferência explícita do operador. CNPJs de Pix recebidos não são usados como identidade da empresa. Nome não equivale a certificação jurídica de titularidade.
4. **Bancos e formatos:** Santander homologado com o arquivo recebido. Adaptador anterior do Banco do Brasil preservado, sem amostra BB nesta rodada. OFX precisa identificar banco/conta e titular (TAXID ou ORGNAME); sem titular é bloqueado. CSV/XLSX bancário precisa do cabeçalho documentado em `README_V1.md` e dos campos de identidade. Outros layouts e PDFs digitalizados ficam em revisão; OCR não está ativo.
5. **Balancete:** o adaptador elimina a camada duplicada do layout nativo observado, identificando o tamanho da fonte da coluna de códigos. Outros layouts/fontes exigem homologação. `complete` significa completude da extração reconhecida, não validação de toda a escrituração. Os indicadores ficam suspensos quando há contas fora do plano ou linhas rejeitadas.
6. **Regras contábeis:** natureza é baseada nas classes do plano Domínio observado e em redutoras explícitas/herdadas. Exceções específicas da empresa exigem revisão humana. Não existe editor de exceções aprovadas, análise de razão individual nem comparação documental da origem de cada lançamento nesta RC1.
7. **Histórico de saldos:** MoM depende de dois XLSX completos consecutivos. Não usa saldo anterior do exercício como mês anterior. A auditoria não infere competência a partir de saldo de abertura.
8. **Conciliação:** 1:N busca até quatro títulos em grupos de até 18 candidatos; N:1 até quatro movimentos por grupo de até 14 candidatos, limitado a 100 sugestões. Não certifica que todos os agrupamentos possíveis foram encontrados. Valores e datas sozinhos nunca confirmam pagamento. Nome/palavras em comum e referência são explicações auxiliares, sem identificação universal por CPF/CNPJ. Parciais não têm baixa de saldo residual; diferenças de valor ficam bloqueadas. Estornos/tarifas são preservados, não compensados automaticamente. Transferências são apenas hipóteses com texto compatível, mesma data e valores opostos.
9. **Duplicidades:** o mesmo arquivo é deduplicado por hash/empresa/tipo. Extratos diferentes com períodos sobrepostos podem repetir transações; o sistema sinaliza coincidências, mas não exclui automaticamente registros legítimos iguais. Não há deduplicação universal entre layouts distintos.
10. **Aprovação:** registra justificativa, data, fontes e evidência. É aplicação local sem autenticação multiusuário; não há identificação individual forte do aprovador, assinatura digital nem trilha imutável contra edição direta do SQLite.
11. **Fiscal:** motor homologado do perfil 743 preservado, com testes sintéticos de cálculo/evidências e persistência de API. O `Entradas.pdf` disponível não é o Resumo por Acumulador de uma página aceito pelo leitor; permaneceu bloqueado. Não foi feita nova homologação fiscal ponta a ponta com um par real fiscal/contábil compatível nesta rodada. Compras, provisões, estoques e regras de outras empresas continuam pendentes de fontes e mapeamentos.
12. **SIEG:** adaptador de fronteira backend criado; transporte/sincronização não implementados. Exige documentação oficial, escopo, credencial nova e autorização antes de produção. Nenhuma chave foi embutida.
13. **Domínio:** não gera TXT oficial nem lança registros; layout de exportação contábil ainda precisa ser homologado.
14. **Frontend:** HTML/CSS/JS modular local, sem migração para React/Tailwind. Figma não foi necessário. Interfaces legadas estão preservadas no código, mas a rota principal usa o workspace v1.
15. **Escala:** tabelas carregam os registros da empresa no navegador; cargas muito maiores que as amostras exigirão paginação e testes de performance. O backup tem limite de restauração de 1 GB. Não expor o servidor local na internet.

## Próxima homologação operacional

Conferir o cadastro bancário existente, atualizar/validar o plano completo da Grãos da Terra, executar o inicializador em Windows, fornecer Resumo por Acumulador compatível e relatórios financeiros representativos para validar os vínculos documentais da rotina. Os 16 cenários antigos ignorados dependem de amostras externas não distribuídas; não foram contabilizados como aprovados.
