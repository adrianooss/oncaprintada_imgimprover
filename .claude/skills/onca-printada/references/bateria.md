# A bateria de qualidade

Duas metades. A automática confere fatos sobre arquivos e asserções sobre
funções. A visual mede o que só um olho mede. **Verde na primeira não dispensa
a segunda** — no projeto de referência do usuário, a bateria visual achou três
defeitos reais com mais de mil testes verdes antes e depois, um deles derrubando o
app inteiro.

---

## Metade 1 — automática

```bash
python scripts/verificar.py
```
Testes de imagem, de API e de tela, laboratório, build, lint e harness, em
paralelo. Depois de `docker compose up -d --build --wait`, rode também com
`--docker`.

### Cobertura atual

| Área | Onde | Guarda |
|---|---|---|
| Path traversal no cache | `test_api.py` | **R3** |
| Bomba de descompressão, teto de upload | `test_api.py` | **R5** |
| Aviso viaja como código | `test_api.py`, `integridade.test.jsx` | **R8, R17c** |
| Fundo exato, sem halo, teto de ampliação (G1–G3) | `test_imagem.py` | **R1, R2** |
| Mesmos pixels para o mesmo original | `test_api.py` | **R23** |
| Resposta atrasada, conferência trocada, lote | `integridade.test.jsx` | **R22** |
| Proveniência completa, sem vazar nome de arquivo | `test_api.py` | **R18, R16** |
| Auto nunca escolhe bw/highcontrast | `test_api.py` | **R19** |
| Deskew endireita (ida e volta) | `test_api.py` | — |
| Códigos de erro estáveis | `test_api.py` | — |
| OCR ordena número antes de palavra | `test_api.py` | **R21** |
| Ponto fraco em JPEG reforçado, quina de caixa limpa | `test_imagem.py` | **R1, R2** |
| Copiar: sucesso, recusa e recusa seguida de sucesso | `copiar.test.jsx` | — |
| Barra de ações quebra linha | `estilo.test.js` | V7 |
| Dica com largura própria, e para baixo sem espaço em cima | `estilo.test.js`, `Tooltip.test.jsx` | V7 |
| Limite de taxa por visitante atrás de outro proxy | `verificar.py --docker` | — |
| Vazamento de Object URL (4 testes) | `App.test.jsx` | **R6, R7** |
| Fallback do `randomUUID` | `App.test.jsx` | — |
| Foco do diálogo, ida e volta | `App.test.jsx` | **R11** |
| Heading em botão, controle aninhado | `App.test.jsx` | **R9** |
| Paridade dos 3 dicionários | `i18n.test.jsx` | **R17b** |
| Erro traduzido nos 3 idiomas | `i18n.test.jsx` | — |
| Fila, ZIP, orientação da prancha | `Lote/PranchaA4.test.jsx` | **R20** |
| Conferência não se apresenta como transcrição | `Conferencia.test.jsx` | **R21** |
| axe em seis telas | vários | WCAG |

O `src/test/setup.js` instrumenta `URL.createObjectURL`/`revokeObjectURL` e
expõe `objectUrls.vivas`. É isso que torna R6 e R7 testáveis — sem essa
instrumentação, vazamento de memória não é observável em teste.

---

## Metade 2 — visual, no navegador

Rode com a app real, de preferência a do Docker (`http://localhost:3000`): só ela
tem nginx e Tesseract. Cada etapa tem uma pergunta de sim/não.

### Antes de acreditar no que viu
- `innerWidth` é o que você pediu? Pane com largura zero já gerou um "defeito" que
  não existia.
- Captura cortada não é página cortada: meça `getBoundingClientRect().right`.
- `element.click()` não conta como gesto do usuário: a área de transferência
  recusa. Use clique real e desvie `navigator.clipboard.write` para um registro,
  senão você apaga o que o usuário tinha copiado.
- Meça cor com `getImageData`, não de olho.
- Mudou o app: reconstrua a pilha antes, ou estará testando a versão velha.

### V1 — o caminho de 4 segundos
Cole um print com Ctrl+V e aperte Enter sem tocar no mouse.
→ O resultado apareceu? O botão estava focado? O foco ficou visível?

### V2 — legibilidade, o produto em si
Com um balancete real de ERP:
→ Os números ficaram mais legíveis que o original **sem mudar de valor**?
→ A zebra da tabela continua uma faixa clara, não cinza sujo?
→ O destaque verde/amarelo continua verde/amarelo, no mesmo tom?
→ Repita com o print salvo em **JPEG**: as quatro quinas da caixa colorida estão
limpas, sem triângulo nem ponto escuro?

### V3 — lightbox
→ Scroll dá zoom **sem rolar a página atrás**?
→ Duplo-clique alterna 100% ↔ 250%?
→ Arrastar move a imagem só quando o zoom > 100%?
→ Esc fecha e o foco volta para o painel que abriu?

### V4 — teclado, do começo ao fim
Tab desde o topo, sem mouse:
→ O skip link aparece no primeiro Tab?
→ Todos os controles são alcançáveis, na ordem visual?
→ Nenhum foco fica invisível ou preso fora do diálogo?

### V5 — contraste, medido
Com o inspetor: texto secundário sobre `--bg`, badge de qualidade, rótulo de
controle, dica do lightbox.
→ Todos ≥ 4,5:1? (ícone e borda: ≥ 3:1)

### V6 — alvos de toque
→ Todo alvo interativo ≥ 24×24 px, incluindo os botões de zoom e o cartão do
histórico?

### V7 — 320 px de largura
Reduza a janela para 320 px **com um resultado na tela**: é quando todos os botões
aparecem. Vazia, a página passava; com o botão Copiar media 486 px.
→ Nada rola horizontalmente? A barra de controles quebra em linhas?
→ A comparação vira coluna única?
→ As dicas cabem na tela nos três idiomas, de 320 a 1920 px e com a página rolada?
Meça as `.tooltip-text`: invisíveis, elas também criam rolagem lateral.

### V8 — carga
Cole 25 imagens seguidas processando cada uma.
→ O histórico parou em 20?
→ A memória da aba estabilizou (DevTools → Memory)?
→ A app continua responsiva?

### V9 — erro
Envie um PDF renomeado para `.png`, e um arquivo de 25 MB. Solte um arquivo
**fora** da área tracejada.
→ O app continua na tela (o navegador não abre o arquivo no lugar dele)?
→ A mensagem é no idioma da interface, específica e diz o que fazer?
→ O `role="alert"` anunciou?

### V10 — conferência de leitura
Processe e clique em "Conferir leitura".
→ Se o servidor tem Tesseract: os retângulos caem **em cima** dos trechos que
eles marcam? Meça — `marca.getBoundingClientRect()` tem de ficar dentro da
`img`, e a posição relativa tem de bater com `caixa.x / largura`.
→ Se não tem: aparece a mensagem de que este servidor não tem a conferência,
no idioma da interface?
→ Um resultado **menor** que o contêiner continua no tamanho natural, sem ser
esticado? (Esticar borra o preview e faz a conferência julgar uma imagem que
não é a que será baixada.)

> jsdom não faz layout e devolve zero para tudo: posição de overlay só se confere
> no navegador.

### V12 — integridade
Com a rede lenta (DevTools), cole A, aperte Enter e cole B antes de A voltar.
→ O resultado de A **não** aparece? Processar B mostra B?
→ No modo sobreposto, dá para arrastar em cima da imagem, não só no controle?

### V13 — copiar, e mensagens que se contradizem
Clique em Copiar com clique real; depois force uma recusa e copie de novo.
→ O botão diz "Copiado" e o que foi para a área de transferência é um PNG do
tamanho do resultado?
→ Depois de dar certo, o aviso da falha anterior **sumiu**? Vale para toda ação
que pode falhar e ser repetida: sucesso e erro nunca juntos na tela.

### V11 — movimento
Com `prefers-reduced-motion: reduce` ligado no SO:
→ O flash da onça é suprimido? (Deve ser: é efeito de tela cheia e alto
contraste, gatilho vestibular e de enxaqueca.)
→ As transições restantes ficam instantâneas?

---

## Quando cada metade é obrigatória

| Mudança | Automática | Visual |
|---|---|---|
| `backend/imagem.py` | sim + `python scripts/juiz.py` | V2, com PNG e JPEG |
| qualquer coisa em `App.jsx` | sim | V1, V3, V4 |
| CSS, ou botão novo | sim | V4, V5, V6, V7 |
| conferência / overlay | sim | **V10** — jsdom não vê |
| estado, requisição, hook | sim | V12, V13 |
| nginx / Docker / compose | sim + `docker compose up` | V1 |
| README / docs | não | não |

---

## Regra de ouro

**Todo defeito corrigido vira teste na mesma mudança (R14).** Se o defeito não
é testável como está, o trabalho inclui torná-lo testável — foi assim que o
`setup.js` ganhou o contador de Object URLs.

E **veja o teste falhar** na versão com o defeito. Dois testes escritos aqui
estavam errados e só isso mostrou: um passava com e sem o conserto; o outro
falhava sempre, porque o Vitest entrega CSS vazio até com `?raw` (leia do disco).
