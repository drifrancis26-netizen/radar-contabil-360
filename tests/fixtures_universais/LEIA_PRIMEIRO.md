# Saldovera | Laboratório de importação universal (sintético)

**84 arquivos de teste, inteiramente inventados. Não representam extratos oficiais dos bancos citados.**

Objetivo: tornar os leitores de extratos bancários e relatórios financeiros tolerantes a formatos diferentes, **sem exigir IA para a leitura cotidiana** e sem comprometer integridade de datas, valores, saldos ou identificação da conta e da empresa.

## Conteúdo

| Formato | Extratos bancários | Financeiros | Total |
|---|---:|---:|---:|
| PDF | 18 | 11 | 29 |
| CSV | 16 | 11 | 27 |
| OFX | 8 | 0 | 8 |
| XLSX | 6 | 8 | 14 |
| TXT | 4 | 2 | 6 |
| **Total** | **52** | **32** | **84** |

Situação-alvo: **71 arquivos válidos**, **10 com bloqueio exigido**, **3 exigindo revisão**. As três categorias se referem à correção *do importador sob a empresa/conta selecionada*, não à autorização automática para lançar dados na contabilidade.

### Como utilizar

1. Abra `INDICE_DE_TESTES.xlsx` para escolher os casos por formato e dificuldade.
2. Leia `PROMPT_PARA_CLAUDE.txt` e entregue ao Claude **este ZIP inteiro** e a versão do Saldovera que ele deve melhorar (ou informe o repositório/branch).
3. Claude deverá analisar primeiro o motor existente (`layouts_v197.py`, `bank_adapters.py`, leitores OFX/CSV/Excel, parsers PDF e fluxos de importação), **sem refazer a aplicação**.
4. Rodar os **84 casos com IA desativada**, em banco isolado / base descartável. Não modificar bases operacionais.
5. Após cada leitura, comparar data, valor, quantidade, titular/conta e saldo com `GABARITO/gabarito_completo.json`.
6. Produzir `RESULTADOS_IMPORTACAO.json` com os resultados reais e executar o avaliador incluído.
7. Repetir tudo após alterações e medir tempo por arquivo, p50/p95 e memória nos arquivos com 1.200 e 10.000 linhas.

### Scripts disponíveis

Conferência do pacote:

```bash
python FERRAMENTAS/validar_integridade.py
```

Avaliação dos resultados exportados pelo Claude:

```bash
python FERRAMENTAS/avaliar_resultados.py RESULTADOS_IMPORTACAO.json
```

**Contrato simplificado de RESULTADOS_IMPORTACAO.json:**

```json
{
  "resultados": [
    {
      "arquivo": "EXTRATOS/PDF/B01_santander_linhas_com_saldo.pdf",
      "status": "aceito",
      "conta": "00321009-8",
      "saldo_final": "83216.46",
      "tempo_ms": 65.4,
      "movimentos": [
        {"data": "2026-09-01", "valor": "12500.00", "referencia": "NF1001", "descricao": "Pix recebido"}
      ],
      "aprovacoes_automaticas": 0,
      "lancamentos_automaticos": 0
    },
    {
      "arquivo": "EXTRATOS/OFX/O06_ofx_fitid_duplicado_conflitante.ofx",
      "status": "rejeitado",
      "erros": ["FITID inconsistente"]
    }
  ]
}
```

Os campos `movimentos` devem trazer **todos os movimentos realmente extraídos**, não apenas uma amostra. O avaliador compara o multiconjunto `(data, valor)`; isso preserva lançamentos repetidos de mesma data/valor e pega omissões ou duplicações. Para casos de alto risco, também avaliar conta, titular e número de documento.

O arquivo `FERRAMENTAS/EXEMPLO_RESULTADOS_IMPORTACAO.json` (quando existente) é **demonstração fabricada da estrutura**, não uma execução do Saldovera. `RELATORIOS/` recebe arquivos gerados pelo avaliador.

### Diferença entre identificar e lançar

- `accept` indica que os lançamentos são legíveis e os controles passaram; **a importação final deve exigir vínculo com empresa e conta e conferência humana**. CSV/TXT sem identificação bancária completa não autorizam associação automática a um banco por suposição.
- `review` significa insuficiência documental, texto escaneado sem OCR validado ou condição que exige operador.
- `reject` significa risco de importar dado errado (outro titular, conta misturada, data inválida, saldo inconsistente, duplicidade conflituosa, arquivo truncado, total divergente).

A origem bancária é fonte primária de **movimentos e saldos bancários**. Relatório financeiro não substitui extrato como prova do saldo no banco. O modo "só financeiro" exige conferência independente e nunca transforma provisões ou títulos em comprovantes de liquidação.

### Cuidados na universalização

- Valores monetários com `Decimal`, sem arredondamento indevido ou mudança de sinal.
- Quantidade e total devem fechar com o próprio arquivo quando há total impresso.
- Captura de **conta completa incluindo dígito**, agência, banco e CNPJ do titular quando disponível.
- Movimentos e saldos diários/mensais devem ser separados; totais impressos jamais viram movimentos.
- Distinguir **compensação bancária**, emissão de título, competência e liquidação.
- Várias contas / filiais / períodos só poderão ser agregados com identificação expressa e consolidação auditável.
- Preservar estornos, IOF, IRRF, tarifas, aplicações, resgates e transferências sem inferir contrapartidas contábeis.
- Detectar transações com `FITID` repetido, mas não eliminar automaticamente dois pagamentos diferentes de mesmo valor/data.
- Não executar fórmulas contidas em históricos de CSV ao reexportar arquivos de resultados.
- Nunca depender de modelos de linguagem para obter números; IA opcional apenas pode sugerir mapeamentos/layouts, exigindo validação do arquivo integral.

### Cobertura e limitações

Esses arquivos são **sintéticos e apenas inspirados em desafios comuns**. Não são réplicas homologadas dos bancos nem cobrem variantes oficiais de todas as instituições. Para considerar um leitor homologado, precisam existir testes adicionais com documentos reais **anonimizados e autorizados** dos clientes, em vários períodos e canais de exportação.

O pacote não implementa o leitor no Saldovera, não valida seus resultados automaticamente sem um adaptador e **não afirma** que algum dos 84 arquivos já foi importado com sucesso pela versão 1.9.9.
