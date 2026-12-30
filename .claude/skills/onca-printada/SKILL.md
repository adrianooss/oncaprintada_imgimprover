---
name: onca-printada
description: Manutenção, evolução e qualidade do Onça Printada — app web que torna legíveis prints de sistemas contábeis brasileiros (balancetes, empenhos, notas, decretos) para uso como prova documental. FastAPI + OpenCV no backend, React + Vite no frontend, Docker Compose. Use SEMPRE que a tarefa tocar qualquer arquivo deste projeto — pipeline de imagem, modos e intensidades, cache, upload/colar/lote/lightbox/histórico, prancha A4, conferência por OCR, acessibilidade, i18n, nginx, Docker, CI, testes ou documentação — mesmo que o usuário não escreva 'Onça Printada'. Traz o mapa do código e os invariantes numerados, cada um com a falha real que o criou. NÃO use aqui skills de outros projetos: descrevem outro app e contaminam o contexto.
---

# Onça Printada — manutenção e evolução

App web que pega um print de sistema contábil e o devolve legível. O usuário
cola com Ctrl+V, aperta Enter, baixa o PNG e cola no relatório.

> **A tese do produto, que decide quase tudo:** isto não é um app de "melhorar
> foto". É um app de **preservação de prova**. O resultado vai para dentro de
> um parecer, uma prestação de contas, um processo de TCE. Daí sai o invariante
> R1, que é a regra mais importante do projeto: **o pipeline nunca inventa
> pixel.** Se a dúvida for "fica mais bonito ou fica mais fiel?", é fiel.
> O detalhamento do domínio está na skill `evidencia-contabil`.

---

## Porta de qualidade

```bash
python scripts/verificar.py            # tudo em paralelo; só detalha o que falhou
python scripts/verificar.py --docker   # com a pilha de pé: root, OCR, CSP, bundle
python scripts/juiz.py                 # mexeu na imagem: o Tesseract piorou?
```

Verde é necessário, **não suficiente**: ninguém ali mede contraste da interface,
alvo de toque ou layout. A bateria visual está em `references/bateria.md` e é
obrigatória antes de fechar mudança de tela.

## Mapa do projeto

```
backend/
  imagem.py            # o pipeline: funções puras, matriz entra, matriz sai
  main.py              # rotas, limites, cache, proveniência, OCR
  bench/               # laboratorio.py (gabarito) e juiz_ocr.py (Tesseract)
  tests/               # test_imagem.py (garantias) e test_api.py (contrato)
frontend/src/
  App.jsx              # orquestração: colar, melhorar, lote, restaurar
  components/          # Controles, InfoQualidade, ZonaUpload, Comparacao,
                       # Lote, PranchaA4, Conferencia, Historico, Lightbox
  hooks/               # useOwnedObjectUrl (R6), useHistorico (R7), useLote,
                       # useConferencia, usePrefereMenosMovimento, useRotulos
  i18n/                # contexto.js (sem componente), index.jsx (provedor),
                       # pt-BR.js, en.js, es.js
  lib/                 # api.js (fetch + cabeçalhos), format.js, zip.js
  integridade.test.jsx # R22: o que está na tela é mesmo daquele arquivo?
  test/setup.js        # instrumenta URL.createObjectURL — é o que prova R6/R7
frontend/nginx.conf    # proxy /api + CSP + gzip
docker-compose.yml     # read_only, cap_drop ALL, no-new-privileges, healthcheck
scripts/               # verificar.py, juiz.py, harness.py, gancho_edicao.py
docs/adr/              # decisões; docs/estudo-pdf.md: evolução em avaliação
```

> **`i18n/contexto.js` e `i18n/index.jsx`** são separados porque o
> `react-refresh` proíbe misturar componente e não-componente no mesmo arquivo.
> Importe de `contexto.js` em tudo que não seja o `main.jsx`.

---

## Invariantes

Cada um tem cicatriz ou razão de domínio. Violar exige motivo escrito.

### Fidelidade (o núcleo)

- **R1 — O pipeline nunca sintetiza conteúdo.** (ADR 0001) Proibido: super-resolução
  generativa, inpainting, difusão, qualquer modelo que invente pixel.
  Permitido: função determinística do original (interpolação, filtro, tom).
  *Um "4" que vira "1" numa super-resolução alucinada é falsificação de
  documento.* IA entra como conferente e juiz, nunca como gerador.
- **R2 — Cor tem significado e não muda.** Verde é conferido, vermelho é glosado.
  Fundo e destaque saem com a cor exata; o traço mantém o matiz. Vale para
  `color` e `text`. As garantias G1 a G3 estão em `references/pipeline.md`.
- **R22 — O que está na tela é daquele arquivo.** Resposta atrasada é descartada
  (`tarefa` no `App.jsx`, `vez` nos hooks), a conferência usa o modo que **gerou**
  o resultado, e trocar de imagem fecha o que falava da anterior. *Cicatriz: colar
  B enquanto A processava mostrava o resultado de A com o nome de B — e
  reprocessar enviava A de novo, em silêncio.*
- **R18 — Todo resultado carrega proveniência** (SHA-256 do original, data,
  modo, intensidade, escala, versão do pipeline, declaração de não-síntese) em
  chunk `tEXt` do PNG, **sem alterar um pixel** — e sem nome de arquivo, que
  costuma conter matrícula ou CPF. (ADR 0002)
- **R21 — O OCR confere, nunca transcreve.** (ADR 0004) Ele devolve *onde* a
  leitura ficou duvidosa, com destaque para valores numéricos. Não substitui o
  número renderizado, não é oferecido para copiar ou baixar, e a interface diz
  que o texto reconhecido não substitui a imagem. Motor **local** (Tesseract):
  um modelo com visão mandaria balancete com CPF para fora (R15/R16).
  **A interface nunca afirma que a imagem está correta.** O alerta pega o que o
  reconhecimento *hesitou* em ler, não o que ele *errou* — numa verificação
  real, `2.1.1.01` virou `211.01` com confiança alta e zero alertas. Por isso o
  resumo diz "nenhum trecho duvidoso", e zero trechos lidos é dito como falha.
- **R20 — A prancha A4 nunca reprocessa a imagem.** Quem gera o PDF é o
  navegador, a partir do PNG original. Biblioteca de PDF rasterizaria de novo,
  e recodificar uma prova é o que o R1 evita. A legenda identifica o original
  pelo **SHA-256 completo**, nunca pela chave de cache de 16 dígitos.
- **R19 — O modo `auto` nunca escolhe `bw` nem `highcontrast`.** Os dois
  descartam informação (cor com significado, tons intermediários). Descartar
  informação de uma prova é decisão do humano, não de heurística.
- **R15 — Nenhuma imagem sai para terceiros.** Sem CDN, sem analytics, sem
  telemetria com conteúdo. CSP `default-src 'self'` no nginx.
- **R16 — O cache é dado pessoal.** Um balancete tem CPF, nome de servidor e
  valor. Enquanto viver em disco: TTL curto, permissão 0700, nome validado,
  nunca em volume persistente. Em produção o `/tmp` é tmpfs (some no restart).

### Backend

- **R3 — Todo identificador vindo do cliente é validado antes de virar
  caminho.** `HASH_RE = ^[0-9a-f]{16}$`. *Cicatriz: `/enhance-cached?file_hash=../…`
  apagava arquivo arbitrário do servidor, porque o caminho expirado é removido
  antes de ser lido. Exploit provado em sandbox antes da correção.*
- **R4 — Nada de CPU pesada no event loop.** OpenCV/NumPy sempre via
  `run_in_threadpool`. *Cicatriz: um upload travava todas as requisições,
  inclusive o `/health` que o compose usa como healthcheck.*
- **R5 — Todo byte tem teto antes de alocar.** Corpo lido em blocos com abort
  (`read_limited`), dimensões conferidas só pelo cabeçalho
  (`guard_input_size`, 40 MP). *Um PNG de 30 KB pode declarar 9000×9000.*
- **R8 — Cabeçalho HTTP só leva código e número**, nunca frase nem nome de
  arquivo. *Cabeçalho aceita latin-1: um "≥" derrubava a resposta com 500.*
- **R23 — Mesmo original, mesmos pixels.** Versões fixadas em
  `backend/requirements.txt`; o PNG grava `OncaPixelsSHA256` e as bibliotecas
  usadas. Subir OpenCV ou NumPy exige medir antes e depois.
- **R13 — O backend não roda como root.** É ele que decodifica bytes não
  confiáveis com bibliotecas C.

### Frontend

- **R6 — Um Object URL, um dono.** Ou o hook `useOwnedObjectUrl` (estado
  atual), ou a entrada de histórico. Nunca o mesmo handle nos dois. O blob por
  baixo é compartilhado; o handle custa nada. *Cicatriz: nenhuma revogação nos
  caminhos normais.*
- **R7 — O histórico tem teto** (`HISTORY_LIMIT = 20`) e revoga o que sai.
  *Cada resultado segura um PNG de 3–15 MB; sem teto a aba morre numa manhã.*
- **R9 — Nenhum controle interativo dentro de outro controle**, e nenhum
  heading dentro de botão. *Cicatriz: `<h2>` dentro de `<button>` e
  `<input type=file>` dentro de `role="button"`.*
- **R10 — Foco não depende de `requestAnimationFrame`.** O ref já está anexado
  quando o efeito roda. *Em aba de segundo plano o rAF é estrangulado e o foco
  nunca chega.*
- **R11 — Diálogo prende o foco e devolve ao gatilho** ao fechar, no Esc e no
  botão. Testado nos dois caminhos.
- **R12 — O bundle de produção nunca embute `localhost`.** `VITE_API_URL` só
  em `.env.development`; o padrão do código é `/api`. O Dockerfile precisa de
  `ARG` **e** `ENV`. *Cicatriz: o `args:` do compose era ignorado e o bundle
  saía apontando para a máquina de quem abrisse o app.*
- **R17 — Zero dependência de terceiros em runtime.** Sem fonte de CDN, sem
  script externo. A CSP quebraria de qualquer forma.

### Processo

- **R17c — O backend manda código, a interface escreve a frase.** Vale para
  erro (`codigo` + `dados`), aviso de qualidade e motivo do modo automático.
  *Cicatriz: interface em inglês com metade da frase em português.*
- **R17b — Toda string visível passa pelo `t()`.** Três dicionários com
  paridade testada (chaves, valores não-vazios e parâmetros de interpolação).
  *Traduzir no fim custou 14,7% do esforço de outro projeto deste usuário.*
- **R14 — Todo defeito corrigido vira teste, na mesma mudança.** Sem exceção.
  É o que impede a segunda ocorrência. Nomeie o teste com a palavra
  `regressão` ou coloque a cicatriz no docstring.

---

## Armadilhas conhecidas

| Sintoma | Causa |
|---|---|
| `preventDefault()` ignorado num `onWheel`/`onTouchMove` | React registra esses eventos como **passivos**. Use listener nativo com `{ passive: false }` |
| Foco não chega em teste ou aba de fundo | `requestAnimationFrame` (R10) |
| `crypto.randomUUID is not a function` | contexto inseguro (http em IP de LAN). Use o `newId()` com fallback |
| `npm install` morre com `edgesOut` | bug do npm 10 com peer ausente. Declare o peer, gere com `--legacy-peer-deps` e só aceite se `npm ci` **puro** passar |
| Cabeçalho de segurança some numa rota | `add_header` num `location` do nginx apaga os herdados |
| `user.upload` não dispara nada no teste | o userEvent respeita `accept="image/*"`. Use `fireEvent.change` |

## O que está decidido (não reabra sem motivo escrito)

- **Backend em Python com OpenCV.** O tempo está no algoritmo, não na linguagem.
- **Pipeline separado das rotas.** `imagem.py` não importa FastAPI, não lê
  ambiente e não toca disco: é isso que o torna mensurável.
- **Sem IA generativa** (ADR 0001) e **sem histórico persistido**.
- **Paleta e identidade da onça.** Âmbar, creme, marrom escuro. Não é assunto
  aberto. Se a skill `ui-ux-pro-max` for invocada, ela **não decide paleta aqui**.
- **PNG como formato de saída**, sem perda.

## Referências (abra quando a tarefa pedir)

| Arquivo | Quando |
|---|---|
| `references/pipeline.md` | entender ou mudar o tratamento da imagem |
| `references/bateria.md` | fechar mudança de tela |
| `references/metodo.md` | planejar fase, decidir se um subagente se paga |
| `references/roadmap.md` | propor feature; o que já foi decidido ou recusado |

Skill `onca-laboratorio` para medir imagem; `evidencia-contabil` para o domínio.
Já instaladas e úteis aqui: `/code-review`, `/security-review`,
`design:accessibility-review`.

## Subagentes

`onca-visual` (navegador real) e `onca-revisor` (julgamento independente). A
bateria automática não tem agente: o script já responde em dez linhas. Só chame
um deles quando o usuário pedir ou concordar.
