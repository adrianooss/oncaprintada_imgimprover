# ADR 0003 — Tema escuro único, sem tema claro

- **Data:** 2026-08-30
- **Situação:** aceita

## Contexto

A ausência de tema claro apareceu na auditoria como item de acabamento. É um
pedido comum e aparentemente barato — trocar tokens de cor e responder a
`prefers-color-scheme`.

Na prática não é barato: exige remapear toda a paleta, revalidar o contraste de
cada elemento nos dois modos, e dobrar a superfície da bateria visual.

## Decisão

O app permanece **escuro apenas**. Não haverá tema claro nem alternador.

O `<meta name="color-scheme" content="dark light">` está declarado para que o
navegador pinte os controles nativos de forma coerente, mas o app não muda.

## Justificativa

O argumento decisivo não é custo, é **função**.

A tela do app existe para o usuário **julgar uma imagem** — decidir se o
balancete ficou legível, se a zebra sujou, se o destaque verde continua verde. O
conteúdo julgado é quase sempre um documento de fundo branco, muito claro.

O entorno escuro é objetivamente melhor para esse julgamento:

- reduz o brilho geral e o ofuscamento, que fadigam em sessões longas;
- aumenta o contraste percebido do conteúdo claro contra a moldura;
- evita que a interface compita com a imagem pela atenção.

Um tema claro colocaria um documento branco sobre uma interface branca — a pior
condição possível para avaliar contraste e nitidez, que é a tarefa.

Some-se a isso que a identidade (âmbar, creme, marrom escuro, a onça-pintada) é
decisão fechada, e um tema claro a diluiria.

## Consequências

**Positivas**

- Uma paleta para manter, uma matriz de contraste para verificar. As 18
  medições de contraste da bateria valem para o app inteiro.
- A ferramenta apresenta a condição certa para a tarefa que ela serve.

**Negativas, aceitas**

- Quem prefere interfaces claras não é atendido. Em ambiente de escritório com
  monitor claro, o contraste com o resto da área de trabalho incomoda alguns.
- Não segue a preferência do sistema, o que contraria a expectativa moderna.

**Mitigações já no lugar**

- `prefers-reduced-motion` é respeitado — a preferência de acessibilidade que
  realmente importa aqui é essa, não a de cor.
- O contraste do tema escuro é medido e passa em WCAG AA com folga.

## Quando reabrir

Se aparecer relato concreto de desconforto de uso prolongado, ou se o produto
ganhar uma tela que não seja de julgar imagem (um painel de lote sem
miniaturas, um relatório), a decisão merece revisão — a justificativa é
funcional e uma função nova pode mudá-la.

Reabrir exige, além do pedido, a revalidação de contraste dos dois temas na
bateria visual.
