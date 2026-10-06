# Compatibilidade dos arquivos contábeis — 06/10/2026

A correção foi reproduzida a partir dos dois anexos fornecidos pelo usuário.
Eles são usados somente na validação local; não fazem parte do repositório,
do pacote de preview ou das fixtures. Os testes automatizados usam workbooks
sintéticos com o mesmo layout e valores inventados.

## Correções

- A conversão para centavos aceita apenas o resíduo de representação binária
  proporcional à magnitude do número. Valores com uma terceira casa decimal
  efetiva, inválidos ou fora do limite continuam sendo rejeitados. Conciliação
  continua exigindo igualdade exata em centavos.
- O leitor reconhece D/C nas seções positivas e negativas do formato numérico
  Excel, inclusive convenção credora positiva. Cores e formatos condicionais
  não são usados para inferir natureza. O valor original é preservado.
- Resumos e rodapés reconhecidos não são tratados como contas. Linhas
  desconhecidas ou contas incompletas continuam dando erro.
- Resultados mensais e acumulados do exercício são armazenados separadamente;
  o acumulado não substitui a série mensal. A conta de apuração com
  classificação própria permanece uma conta, mesmo com nome parecido.
- Classificações repetidas com códigos reduzidos diferentes são mantidas
  separadas, inclusive nas tabelas, revisões, exportação e fechamentos. A
  repetição aparece como aviso. Descendentes com ancestral ambíguo não recebem
  um pai arbitrário; a inferência de grupo exige consenso dos ancestrais.
- A data de emissão/hora ao lado do período não muda a competência da análise.
- Os nomes completos dos grupos de receitas e custos/despesas usados pelo
  exportador passam a ser reconhecidos, sem inferência cega pelo código.

## Evidência

Validação dos anexos: 1.102 contas de Balancete e 808 de Comparativo, cobrindo
janeiro a junho de 2026. Os seis resultados mensais explícitos conciliam
exatamente com a recomposição assinada. Divergências de conciliação e contas
sem par permanecem visíveis para revisão; a correção não força igualdade nem
transforma ausência em saldo zero.

129 testes em cinco arquivos aprovados, build Vite concluído e smoke da
interface em Chromium. Balancete permanece a fonte de saldo e natureza;
Comparativo permanece histórico e apoio à conciliação. Não houve deploy
de produção.
