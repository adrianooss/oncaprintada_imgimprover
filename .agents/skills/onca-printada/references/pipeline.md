# O pipeline de imagem (versão 3)

`backend/imagem.py`, só funções puras. Rotas, cache e proveniência ficam em
`backend/main.py`. Para mexer aqui, siga a skill `onca-laboratorio`.

## A ideia: reentintar

Até a versão 2 o app escurecia a imagem inteira (gamma, CLAHE) e tentava proteger
o fundo com máscaras. A proteção vazava: zebra manchada, halo, destaque lavado, e
o texto cinza ainda abaixo do mínimo de contraste. A versão 3 inverte a ordem:
primeiro descobre o que é fundo e **não encosta nele**.

    saída = fundo + ganho × (pixel − fundo)

É multiplicação, então o desenho da letra não muda; só a tinta fica mais forte.
O ganho mira uma razão de contraste WCAG e nunca é menor que 1: texto que já está
bom sai como entrou.

| Garantia | O que é | Como se obtém |
|---|---|---|
| **G1** | fundo sai com o byte que entrou | só pixel de traço é convertido e somado |
| **G2** | nenhum pixel sai da faixa dos vizinhos | Lanczos e nitidez cortados no mínimo/máximo 3x3 da origem |
| **G3** | ampliação ≤ 3x e saída ≤ 32 MP | `escala_para` |

## As etapas

1. **`achar_fundo`** — fundo é todo pixel coberto por alguma janela 5x5 lisa. Traço
   de letra tem 1 a 3 px e não cabe nela; zebra e caixa cabem.
   `_estender_pela_cor` completa o verde espremido em etiqueta apertada. O traço
   herda a cor do fundo mais próximo.
2. **`_reguas`** — reta de 31 px ou mais, e fina, é linha de tabela: fica como está
   e não conta como tinta da vizinhança.
3. **`_reentintar_faixa`** — acha a tinta mais forte numa vizinhança 13x7 (alta e
   estreita: a letra inteira, sem misturar com a do lado), calcula o ganho até o
   alvo (teto 6) e suaviza só sobre o traço.
4. **`ampliar`** — até 2400 px de largura, Lanczos e unsharp presos à faixa (G2).
   Menos de 1,15x não amplia: reamostrar à toa só piora.

Imagem alta é processada em faixas com sobra, para a memória não crescer com a
altura. A cor só é convertida no traço (5 a 20% da tela).

Só ganha reforço o que está do mesmo lado do texto: com letra branca no verde, um
pixel mais escuro que o verde é sujeira.

**Print que passou por JPEG** (`teve_perda`): bilateral mais um desfoque mínimo
antes, fundo com tolerância maior e corrigido pela mediana local
(`_corrigir_heranca`), e chuvisco fraco e isolado atenuado em vez de reforçado.

**Conferência por OCR:** lê uma cópia sem as linhas da tabela (`sem_reguas`),
porque o Tesseract toma grade escura por figura e pula o texto.

## Os modos

| Modo | Para quê | Como |
|---|---|---|
| `color` | tela com destaque de cor | reentintar; alvo 4,5 / 7 / 12 |
| `text` | editor, CSV, terminal | o mesmo, mais brando: o cinza do comentário é escolha do tema |
| `bw` | tons de cinza | converte e reentinta; zebra e caixas continuam |
| `highcontrast` | impressão, baixa visão | preto no branco pela diferença de **cor**, não de luz: vermelho sobre verde aparece |
| `scan` | foto ou papel | divide pela sombra, tira grão, endireita (Hough com consenso), clareia sem serrilhar |
| `auto` | padrão | escolhe entre `color`, `text` e `scan`; nunca os que descartam informação (R19) |

Intensidade: leve = AA (4,5:1), média e automática = AAA (7:1), forte = 12:1.
O `scan` não usa intensidade e devolve `n/a`.

## O que não funcionou (não tente de novo sem dado novo)

| Tentativa | Resultado |
|---|---|
| CLAHE | clareia e escurece por bloco; a zebra vira mancha e a mesma cor sai em dois tons |
| Gamma global com máscara de fundo | borda da máscara aparece como halo |
| Otsu no alto contraste | apagava valor em caixa colorida e trocava forma de dígito |
| Binarização adaptativa no papel | serrilha e fecha o miolo do 6 e do 8 |
| Corte seco de chuvisco | roía "88" |
| Alisar menos o JPEG | o Tesseract passa a errar o dobro |
| Vizinhança quadrada 13x13 | "1" fino ao lado de "M" ficava sem reforço |
| Subir o corte de tinta fraca na página toda | limpa a quina da caixa em JPEG, mas apaga ponto de milhar: 466 → 452 valores certos. O corte só sobe a 8 px de onde o fundo muda de cor |
| Vizinhança 13x5 | mais contraste, mas mexe na cor do destaque em JPEG |
