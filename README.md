# Onça Printada

> **Experimento de Vibe Coding** — projeto desenvolvido inteiramente com [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (Anthropic): o desenvolvedor descreve a intenção em linguagem natural e a IA implementa, itera e refina. Da arquitetura ao logo, nada foi escrito à mão.

Aplicação web que torna legíveis screenshots de sistemas contábeis brasileiros — balancetes, empenhos, notas fiscais, decretos — para uso em relatórios, prestações de contas e processos de tribunal de contas.

---

## A tese do produto

Isto **não é um app de melhorar foto**. É um app de **preservação de prova**.

O resultado vai para dentro de um parecer técnico, uma prestação de contas ao TCE, um processo administrativo. Daí decorre a regra que governa todo o resto:

> **O pipeline nunca sintetiza conteúdo.**
>
> Permitido: interpolação, filtro, correção tonal — funções determinísticas do original.
> **Proibido:** super-resolução neural, inpainting, difusão, qualquer IA que preencha pixel.

Um modelo generativo, diante de um "4" com 6 pixels de altura, produz o glifo mais plausível — que pode ser "1". O resultado parece nítido e **está errado**. Num documento oficial isso não é um defeito de qualidade: é um documento adulterado entregue a um órgão de controle.

É por isso que a ampliação é limitada a 3×: acima disso não há informação a recuperar, só invenção plausível.

**Onde a IA entra:** como conferente e juiz — escolher modo, comparar antes/depois, alertar "este valor ficou ilegível". Nunca como geradora de pixel. É exatamente o que a **conferência de leitura** faz.

---

## Funcionalidades

### Processamento
- **6 modos**: Automático, Colorido, Preto & Branco, Alto Contraste, Texto/Código, Scan de Papel
- **4 intensidades**: Automática e Média (contraste AAA, 7:1), Leve (AA, 4,5:1), Forte (quase preto, 12:1)
- **Modo automático real**: detecta se é captura de tela, editor de código ou papel fotografado, e diz o porquê da escolha. Nunca escolhe P&B nem Alto Contraste — esses **descartam** informação, e descartar informação de uma prova é decisão do humano
- **Reentinta em vez de corrigir**: descobre o que é fundo, não encosta nele, e reforça só o traço até um contraste WCAG. Zebra e destaque colorido saem com a cor exata que entraram; texto que já está bom não muda
- **Ampliação honesta**: até 3×, sem contorno claro em volta da letra
- **Print de WhatsApp**: reconhece o estrago do JPEG e o alisa antes de reforçar
- **Cache por hash**: reprocessar com outras configurações não exige reenvio
- **Conferência de leitura**: passa um OCR pelo resultado e marca na imagem os trechos lidos com baixa confiança, destacando os que são valores numéricos. Não transcreve nem substitui nada — o alerta é o produto, porque o único conserto real para texto pequeno demais é refazer a captura na origem

### Interface
- **Ctrl+V → Enter**: cole um print e processe sem tocar no mouse
- **Copiar**: leva o resultado direto para o Word (em `https` ou `localhost`)
- **Lote**: solte até 50 imagens, processe em fila e baixe tudo num `.zip`
- **Prancha A4**: monta o lote em folhas prontas para imprimir ou salvar em PDF, uma por resultado, com a legenda de procedência. Cada folha escolhe retrato ou paisagem pela forma da imagem — um balancete é faixa larga e baixa, e em retrato desperdiçaria dois terços da página
- **Comparação sobreposta**: divisória arrastável (e operável por teclado) para julgar nitidez com os dois no mesmo ponto da tela
- **Lightbox com zoom**: scroll, arrastar, duplo-clique
- **Histórico da sessão**: últimos 20 resultados, restauráveis
- **3 idiomas**: português, inglês e espanhol, detectados do navegador

### Proveniência
Cada PNG baixado carrega nos metadados (`tEXt`), sem alterar um único pixel:

| Campo | Conteúdo |
|---|---|
| `OncaOriginalSHA256` | hash do arquivo original |
| `OncaProcessadoEm` | data e hora em ISO 8601 UTC |
| `OncaModo` / `OncaIntensidade` | o que foi efetivamente aplicado |
| `OncaEscala` / `OncaDimensaoOriginal` | fator e dimensões de origem |
| `Software` / `OncaBibliotecas` | versão do pipeline e das bibliotecas — sem elas o resultado não é reproduzível |
| `OncaPixelsSHA256` | hash dos pixels: prova que a imagem não foi alterada depois |
| `OncaDeclaracao` | declaração de que nada foi sintetizado |

É o que separa "melhorei um print" de "apliquei uma transformação documentada e reproduzível sobre um original identificável".

### Privacidade
Sem conta, sem servidor de histórico, sem terceiros. A imagem fica em cache por até 30 minutos apenas para reprocessamento, em `tmpfs` (some no restart do container), com permissão `0700` e nome validado. Um balancete tem CPF, matrícula e remuneração — o cache é dado pessoal e é tratado como tal.

### Acessibilidade (WCAG 2.2 AA)
Hierarquia de headings correta · labels explícitos · tooltips só no foco de teclado · diálogo com foco preso e devolvido ao gatilho · `aria-live` para status · `role="alert"` para erros · progresso indeterminado sem valores fantasma · skip link · contraste mínimo 4,5:1 (18 elementos medidos, zero falhas) · alvos ≥ 24×24 px · sem rolagem horizontal a 320 px · flash suprimido sob `prefers-reduced-motion`.

---

## Stack

| Componente | Tecnologia |
|---|---|
| Backend | Python 3.13 · FastAPI · OpenCV · NumPy · Pillow · Tesseract |
| Frontend | React 19 · Vite 7 (sem dependência de runtime além do React) |
| Testes | pytest, Vitest com Testing Library e axe, e um laboratório que mede a imagem contra gabarito |
| Deploy | Docker Compose: nginx + uvicorn, backend não-root, filesystem read-only |

---

## Como rodar

### Desenvolvimento

```bash
cd backend && python -m venv .venv && .venv/Scripts/python.exe -m pip install -r requirements-dev.txt
```

```bash
cd backend && .venv/Scripts/python.exe -m uvicorn main:app --reload --port 8000
```

```bash
cd frontend && npm install && npm run dev
```

Frontend em `http://localhost:5173`, backend em `http://localhost:8000`.

### Docker

```bash
docker compose up --build
```

Frontend em `http://localhost:3000`. O backend fica só no loopback e é acessado pelo proxy `/api` do nginx.

### Bateria de qualidade

```bash
python scripts/verificar.py
```

Testes, laboratório de imagem, build e lint, em paralelo. Verde é necessário, **não suficiente**: a bateria visual está em `.claude/skills/onca-printada/references/bateria.md`.

Mexeu no tratamento da imagem? `python scripts/juiz.py` põe o Tesseract para ler o antes e o depois.

---

## Modos

| Modo | Uso ideal | Técnica |
|---|---|---|
| **Automático** | qualquer print | detecta tela/editor/papel e a intensidade |
| **Colorido** | sistemas com destaques (verde, amarelo, lilás) | reforça só o traço; fundo e destaque intocados |
| **Preto & Branco** | leitura limpa de tabelas | tons de cinza, com zebra e caixas preservadas |
| **Alto Contraste** | acessibilidade / impressão | preto no branco pela diferença de cor, não só de luz |
| **Texto/Código** | CSV, editores, terminais | como o colorido, mais brando: respeita o tema |
| **Scan de Papel** | fotos e scans | remove sombra e grão, endireita, sem serrilhar |

### Por que estas escolhas

ERPs governamentais brasileiros (Betha, Fiorilli, IPM, Elotech, GRP) renderizam texto cinza claro sobre branco, zebra de tabela em `#f7f7f7` e destaques coloridos **com significado** (verde = conferido, vermelho = glosado). Um auto-enhance genérico suja a zebra e dessatura o destaque — mudando a informação.

Como funciona: `.claude/skills/onca-printada/references/pipeline.md`. Por que é assim, com números: `docs/adr/0005-reentintar.md`.

---

## API

### `POST /enhance`

| Parâmetro | Tipo | Default | Opções |
|---|---|---|---|
| `file` | Upload | obrigatório | PNG, JPEG, WebP, BMP, TIFF · até 20 MB e 40 MP |
| `mode` | Query | `auto` | `auto`, `color`, `bw`, `highcontrast`, `text`, `scan` |
| `strength` | Query | `auto` | `auto`, `light`, `medium`, `heavy` |

Todas as rotas respondem em `/v1/…` (canônico) e na raiz (compatibilidade).

Cabeçalhos de resposta: `X-Image-Width` · `X-Image-Height` · `X-Image-Mode` · `X-Image-Strength` · `X-Mode-Reason` · `X-Mode-Signal` · `X-Quality-Score` · `X-Quality-Warning` · `X-Scale-Factor` · `X-File-Hash` · `X-Original-SHA256` · `X-Processing-Time-Ms` · `X-Pipeline-Version`

`X-File-Hash` (16 dígitos) é **chave de cache**; `X-Original-SHA256` (64) é o que **identifica a prova** e vai impresso na prancha A4.

`X-Mode-Reason` sai como **código** (`tela`, `editor`, `papel`), não como frase: a interface tem três idiomas e é ela quem escreve o texto. O mesmo vale para `X-Quality-Warning` (`imagem_minuscula`, `imagem_pequena`) e para os erros.

### `POST /enhance-cached`
Reprocessa pelo `file_hash` (16 dígitos hex, validado), sem reenvio.

### `POST /analyze`
Analisa a qualidade sem processar.

### `POST /conferir`

Roda o OCR sobre o resultado processado e devolve os trechos lidos com baixa
confiança — com caixa delimitadora, para marcar na imagem.

| Parâmetro | Tipo | Default |
|---|---|---|
| `file_hash` | Query | obrigatório |
| `mode` / `strength` | Query | `auto` |
| `limite` | Query | `70` (confiança abaixo da qual o trecho entra na lista) |

Responde `503 ocr_indisponivel` quando o servidor não tem o Tesseract instalado
e `504 ocr_demorou` quando a leitura passa do tempo. `total_palavras: 0` quer
dizer que nada foi lido, e não que está tudo bem.
`GET /health` informa isso em `{"ocr": true|false}`.

**O que ele não faz:** substituir o número renderizado pelo texto reconhecido.
Isso viraria transcrição sem fé pública disfarçada de imagem original.

### Formato de erro

Todo erro devolve um código legível por máquina, para a interface traduzir:

```json
{ "detail": { "codigo": "imagem_grande_demais",
              "mensagem": "Imagem acima de 40 MP...",
              "dados": { "limite_mp": 40 } } }
```

A `mensagem` em português serve para quem chama a API direto; o `codigo` é o que
o frontend usa para escolher o texto no idioma do usuário.

### `GET /health`
`{"status": "ok"}` — usado como healthcheck do container.

### Limites
120 requisições por minuto por IP (429 com `Retry-After`) · 4 pipelines simultâneos (503 se saturar) · cache com cota de 512 MB.

Configuráveis por variável de ambiente: `ALLOWED_ORIGINS`, `RATE_LIMIT`, `RATE_WINDOW`, `MAX_CONCURRENT`, `CACHE_MAX_BYTES`, `LOG_LEVEL`, `OCR_LIMITE`, `OCR_LANG`, `OCR_TEMPO_MAX`, `CONFIAR_NO_PROXY`.

`CONFIAR_NO_PROXY=1` faz o limite de taxa usar o `X-Real-IP`. Ligue **só** atrás de um proxy seu (o compose já liga): exposto direto, qualquer um inventaria o próprio IP.

Com outro proxy na frente (Caddy, Traefik), não há nada a configurar: o nginx lê o visitante no `X-Forwarded-For`, desde que ele chegue por um endereço de rede interna.

---

## Estrutura

```
backend/
  imagem.py               o pipeline, só funções puras
  main.py                 rotas, limites, cache, proveniência, OCR
  bench/                  laboratório de imagem e juiz por OCR
  tests/                  garantias da imagem e contrato da API
  Dockerfile              usuário onca (uid 10001), não-root
frontend/
  src/
    App.jsx               orquestração
    components/           Controles, Comparacao, Lote, Historico, Lightbox, ...
    hooks/                useOwnedObjectUrl, useHistorico, useLote, ...
    i18n/                 pt-BR, en, es + provedor
    lib/                  api, format, zip
  nginx.conf              proxy /api + CSP + gzip
docker-compose.yml        read_only, cap_drop ALL, no-new-privileges
scripts/                  verificar, harness, gancho de edição
docs/                     decisões (adr/) e estudo de PDF
AGENTS.md, .claude/       instruções, skills e subagentes
```

---

## Desenvolvimento com agentes

O projeto carrega sua própria memória operacional em `.claude/`:

- **`onca-printada`** — mapa do projeto e os invariantes, cada um com a cicatriz que o originou
- **`onca-laboratorio`** — medir a imagem antes e depois de mexer nela
- **`evidencia-contabil`** — o domínio: fidelidade, proveniência, LGPD, o que o TCE exige
- **`onca-visual`** · **`onca-revisor`** — subagentes de auditoria visual e de revisão independente

`.agents/` e `.codex/` são espelhos para o Codex, gerados por `python scripts/harness.py`.

Regra que vale para qualquer contribuição, humana ou não: **todo defeito corrigido vira teste na mesma mudança**.

---

## Licença

MIT — ver [LICENSE](LICENSE).
