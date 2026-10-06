# AGENTS.md — Radar Contábil 360

## Missão

Evoluir o Radar Contábil 360 sem quebrar as regras contábeis já definidas.

## Regras não negociáveis

1. **Balancete é a fonte principal para análise de saldo e natureza.**
2. **Comparativo de Movimento é histórico/evolução**, não saldo final.
3. **Conta virada só pode ser afirmada com base em saldo do Balancete**, respeitando natureza esperada e exceções.
4. Movimento negativo/positivo no Comparativo, isoladamente, **não prova erro contábil**.
5. Contas redutoras devem ser tratadas como exceções esperadas quando aplicável.
6. Alertas são **indicadores para revisão**, não prova de irregularidade.
7. Não inferir liquidez, capital de giro ou posição patrimonial a partir de relatório de movimento.
8. Toda mudança no motor contábil deve vir acompanhada de testes.
9. Não complicar a experiência com parâmetros técnicos desnecessários. A inteligência deve ficar por trás.

## UX

O fluxo principal deve ser simples:

- carregar Balancete;
- carregar Comparativo;
- visualizar dashboard;
- revisar contas/pendências;
- salvar fechamento;
- exportar.

Evitar:
- campos técnicos sem necessidade;
- excesso de filtros;
- textos longos;
- termos contábeis sem explicação quando exibidos ao cliente.

## Arquitetura alvo

Separar progressivamente em:

- parser de arquivos;
- normalização de contas;
- motor de natureza;
- conciliação Balancete × Comparativo;
- análise de variações;
- workflow de revisão;
- relatórios/exportações;
- interface.

## Política de mudanças

Antes de refatorar:
1. reproduzir comportamento atual em testes;
2. preservar regras do domínio;
3. fazer mudanças incrementais;
4. evitar reescrita total sem necessidade.

## Resultado mensal

Em relatórios de movimento, não usar `abs(receitas) - abs(custos)` como regra universal.
Quando o relatório traz linha explícita de resultado, ela deve ser capturada e reconciliada com a recomposição assinada.

## Segurança

Por enquanto o app é sem login/banco central. Dados locais podem usar `localStorage`, mas não devem ser tratados como persistência corporativa definitiva.
