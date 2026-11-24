---
name: Saldovera
description: Mesa de trabalho do escritório de contabilidade. Papel, tinta, petróleo e um único âmbar.
colors:
  primary: "#0F4C5C"        # petróleo: marca, barra de cima, ação de marca
  primary-hover: "#0A3440"
  secondary: "#12242B"      # tinta: texto e botão principal sólido
  tertiary: "#F2A541"       # âmbar: único destaque (foco, marca-texto, check da prova)
  neutral: "#F7F5F0"        # papel: fundo da página
  surface: "#FFFFFF"
  surface-2: "#FBFAF7"
  ink-2: "#34474F"
  muted: "#5D6C72"
  line: "#E5E1D8"
  line-strong: "#D2CCBF"
  mark: "#F7C77A"
  positive: "#1C7B51"
  negative: "#B03A26"
  warning: "#9A6211"
  info: "#2F6FB0"
  dark-bg: "#0B1A1F"
  dark-surface: "#11252B"
typography:
  display:
    fontFamily: DMF Display
    fallback: "DMF Serif, Georgia, serif"
    use: título de página e de seção
  h1: { fontFamily: DMF Display, fontSize: 30px, fontWeight: 600 }
  h2: { fontFamily: DMF Display, fontSize: 19px, fontWeight: 600, letterSpacing: -0.01em }
  body-md: { fontFamily: Inter, fontSize: 14px, lineHeight: 1.5 }
  body-sm: { fontFamily: Inter, fontSize: 13px }
  label-caps: { fontFamily: Inter, fontSize: 11.5px, fontWeight: 600, letterSpacing: 0.045em, textTransform: uppercase }
  numeric: { fontVariantNumeric: tabular-nums }
rounded:
  sm: 6px
  md: 8px       # campo, botão
  tile: 12px    # bloco dentro de cartão
  card: 16px    # cartão de seção
  pill: 999px   # selo
spacing:
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
  xl: 40px
  content-max: 1440px
motion:
  ease-arrive: "cubic-bezier(.16,1,.3,1)"
  touch: 120ms
  state: 200ms
  layer: 320ms
components:
  button-primary: { backgroundColor: "#12242B", textColor: "#FFFFFF", rounded: 8px, minHeight: 38px }
  button-brand: { backgroundColor: "#0F4C5C", textColor: "#FFFFFF", rounded: 8px }
  button-danger: { backgroundColor: "#B03A26", textColor: "#FFFFFF", rounded: 8px }
  card: { backgroundColor: "#FFFFFF", borderColor: "#E5E1D8", rounded: 16px, shadow: none }
  input: { minHeight: 36px, rounded: 8px, borderColor: "#D2CCBF" }
  badge: { minHeight: 22px, rounded: 999px, fontSize: 12px, fontWeight: 500 }
  table-header: { fontSize: 11.5px, textTransform: uppercase, textColor: "#5D6C72" }
---

## Overview

O Saldovera parece um livro contábil bem impresso, não um painel de startup. Fundo de papel, tinta escura, títulos em serifa, números alinhados. A cor de marca é o verde-petróleo; o âmbar é o único destaque e aparece pouco. A tela serve a quem confere números o dia inteiro: densidade com calma, uma coisa em foco por vez.

Os valores acima vêm de `assets/dmf_ds.css` (tokens) e `assets/padrao.css` (cartão, campo, movimento). Tela nova usa os tokens; não escreve cor direto.

## Colors

- **Petróleo (#0F4C5C):** barra de cima, ícone da tela, ação de marca. Nunca como fundo de área de leitura.
- **Tinta (#12242B):** texto e o botão principal de cada tela. Um botão sólido por área.
- **Âmbar (#F2A541):** foco do teclado, marca-texto do número principal, check da prova do saldo. Não é cor de botão nem de texto corrido.
- **Papel (#F7F5F0):** fundo. Cartões são brancos sobre o papel.
- **Verde, vermelho, ocre, azul:** só com sentido (confere, diverge, atenção, informação). Vermelho em botão apenas para ação que apaga.
- **Modo escuro:** fundo #0B1A1F e superfícies #11252B; os mesmos papéis, nunca só "inverter".
- Contraste mínimo AA (4,5:1 no texto, 3:1 em texto grande).

## Typography

- Títulos de página e de seção em **DMF Display** (serifa). Texto, rótulos e tabelas em **Inter**.
- Rótulo em caixa alta só em cabeçalho de tabela e rótulo de indicador; não em cima de todo título.
- Todo número de valor usa algarismos de mesma largura. Negativo com o sinal "−" e, quando couber, vermelho.
- Frase da tela em português simples, verbo no começo do botão ("Importar arquivos", "Aprovar 8"). O produto é universal: "sistema contábil", nunca o nome de um fornecedor.

## Layout

- Conteúdo com no máximo 1.440 px. Página = cabeçalho da tela (ícone, título, período, ações à direita) e cartões de seção empilhados.
- Cartão de seção: branco, borda fina, raio de 16 px, **sem sombra**. Sombra só no que flutua (diálogo, menu, aviso) ou responde ao mouse.
- Sem barra colorida de um lado só em caixa arredondada: estado se mostra com borda inteira e fundo levemente tingido.
- Tabela é o centro das telas de trabalho. Até 700 px de largura, cada linha vira um cartão.

## Motion

- Curto e com desaceleração: 120 ms para toque, 200 ms para mudança de estado, 320 ms para camada que chega. Sem quique, sem laço.
- O alvo do mouse não se mexe; responde com borda, sombra ou clarão.
- Indicador pode contar até o valor uma vez; o texto final é sempre o calculado pela tela.
- Com "reduzir movimento", fica só uma troca rápida de opacidade.

## Components

- **Confirmação:** diálogo próprio (`SVConfirma`). Título é a pergunta, consequência embaixo, botão com o nome da ação. Ação que apaga em vermelho, foco em "Cancelar".
- **Selo:** pílula de 22 px, fundo suave da cor do estado, texto na cor forte.
- **Área de soltar arquivo:** tracejado, fundo de papel, ícone de envio.
- **Assinatura da marca:** linha dupla de total e check âmbar, reservada ao momento da prova do saldo.

## Do's and Don'ts

- Faça: um botão sólido por área; números alinhados à direita; estado sempre com texto, não só com cor.
- Não faça: gradiente roxo, vidro fosco, sombra em todo cartão, palavra colorida no meio do título, fileira de cartões idênticos com ícone, emoji como ícone.
- Regras de produto que a tela nunca contradiz: aprovação humana em tudo; o saldo do banco manda; nenhum dado de cliente em material de divulgação.
