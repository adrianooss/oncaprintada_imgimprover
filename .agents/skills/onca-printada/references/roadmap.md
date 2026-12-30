# Roadmap — o que já foi feito, o que falta, o que foi recusado

Atualizado em 30/12/2026, depois da versão 3 do pipeline.
Antes de propor feature nova, olhe aqui: pode já estar analisada e recusada.

Critério de ordenação: **quanto do produto a mudança destrava**, não quanto
custa. Uma correção barata que ninguém percebe vale menos que uma cara que muda
o que o app é.

---

## Fechado (não reabrir sem motivo escrito)

| Decisão | Onde está registrada |
|---|---|
| Sem IA generativa no caminho da imagem | **ADR 0001** · R1 |
| Proveniência em chunk `tEXt` do PNG | **ADR 0002** |
| Tema escuro único, sem tema claro | **ADR 0003** |
| Backend Python + OpenCV | o tempo está no algoritmo, não na linguagem |
| Reentintar o traço, fundo intocado | **ADR 0005** |
| PNG como saída | prova documental não usa formato com perda |
| Paleta e identidade da onça | nem `ui-ux-pro-max` decide isso aqui |
| Ctrl+V → Enter como caminho principal | toda feature nova disputa com ele e a maioria perde |
| Sem conta e sem histórico no servidor | decisão de privacidade, não limitação |
| **Sem persistência do histórico** | decidido em 31/08/2026: o histórico morre com a aba. Persistir traria um banco de prints com CPF no navegador em troca de conveniência; a promessa de que nada sobra vale mais |
| OCR confere, nunca transcreve | **ADR 0004** · R21 |

---

## Entregue na versão 3 (30/12/2026)

Motor refeito e medido, integridade da tela (R22), botão Copiar, lote que
reprocessa e espera o limite de taxa, conferência que admite não ter lido nada.
Lista completa no `CHANGELOG.md`.

## Entregue na versão 2

| # | Item | Nota |
|---|---|---|
| P1 | Modo automático real (tela / editor / papel), com motivo exposto | nunca escolhe bw nem highcontrast — descartam informação |
| P2 | Proveniência no PNG | ADR 0002 |
| P3 | Lote até 50 imagens, fila em série, `.zip` sem dependência | |
| P4 | i18n pt-BR / en / es, com detecção e persistência | nasceu junto, não retrofit |
| P6 | `App.jsx` modularizado em components / hooks / lib / i18n | |
| P7 | CI: pytest, bateria do frontend, e checagem de R12 e R13 no container | |
| P8 | Limite de taxa por IP + cota de disco no cache | |
| P9 | Log estruturado em JSON, sem conteúdo nem nome de arquivo | |
| P10 | `prefers-reduced-motion` suprime o flash | WCAG 2.3.3 |
| P12 | Comparação sobreposta com divisória operável por teclado | |
| P13 | LICENSE (MIT) | |
| P14 | `logo.png` 473 KB → 44 KB | −91%, sem perda visível |
| P15 | Semáforo de concorrência no backend | |
| — | Deskew por Hough com consenso; corrigido erro de sinal que dobrava a inclinação | |
| — | Tooltip só no foco de teclado (`:has(:focus-visible)`) | abria sozinho e cobria o cabeçalho |
| — | Manifest, meta description, Open Graph, theme-color | |
| P16 | Prancha A4: uma folha por resultado, legenda de procedência, orientação por folha | R20 |
| P17 | Versionamento da API (`/v1` + raiz por compatibilidade) | |
| — | `X-Original-SHA256`: hash completo, separado da chave de cache de 16 dígitos | |
| — | Erros com código legível por máquina, traduzidos nos três idiomas | |
| P5 | Conferência de leitura (OCR local), com marcação na imagem | R21 · ADR 0004 |
| — | Bateria de testes onde não havia nenhum | |

---

## Faixa 1 — o que mais destrava agora

### P23. Validar com print real
As telas do laboratório são sintéticas. Dez prints reais, sem dado pessoal, de
ERPs diferentes valem mais que qualquer ajuste novo no algoritmo. Ficam em
`amostras/`, fora do Git: o repositório é público.

### P24. PDF (aguardando decisão)
Estudo com protótipo medido em `docs/estudo-pdf.md`. Etapa 1: os prints do PDF
entram no lote. Etapa 2: o PDF volta com o texto intacto e só as imagens trocadas.

### P22. Folha de rosto da prancha
A prancha entrega N folhas soltas. Uma folha de rosto com a lista dos anexos e
o hash de cada um transformaria o conjunto numa peça única, citável por número
de anexo — que é como o documento é referenciado dentro do processo.

---

## Faixa 2 — sustenta o que existe

| # | Item | Nota |
|---|---|---|
| P18 | Cache compartilhado entre réplicas | o `/enhance-cached` quebra com escala horizontal |
| P19 | Progresso real de upload | a barra da imagem única ainda é decorativa (a do lote é real) |
| P20 | Métricas expostas (Prometheus) | o log estruturado já dá a base |

---

## Faixa 3 — acabamento

Breakpoints além dos dois atuais (`max-width: 700px`) — a 320 px já não há
rolagem horizontal, mas o intervalo 700–1000 px é apertado · PWA com service
worker (o manifest já existe; falta o offline) · `docs/` com diagrama do
pipeline.

---

## Analisado e recusado

| Ideia | Por que não |
|---|---|
| Super-resolução neural / Real-ESRGAN / difusão | **ADR 0001.** Inventa traço de caractere; num documento contábil isso é adulteração |
| "Deixar mais bonito" — vinheta, saturação, curva estética | o resultado é prova, não peça gráfica |
| Tema claro | **ADR 0003.** Entorno escuro é melhor para julgar documento claro |
| OCR substituindo o texto renderizado | vira transcrição sem fé pública disfarçada de imagem original |
| Reescrever o backend em Rust/Go | o gargalo é o algoritmo, não a linguagem |
| Login e contas | cria obrigação de LGPD sem entregar valor |
| Transformar páginas de PDF em imagem | destrói o texto pesquisável; o caminho certo está no estudo (P24) |
| Registro de proveniência em servidor | criaria banco de prints de balancete — o oposto da decisão de privacidade |

---

## Como uma ideia entra aqui

Três perguntas, nesta ordem (a primeira mata a maioria):

1. Viola **R1**? → não entra.
2. Precisa nascer traduzível / tematizável / persistível? → nasce assim.
3. Compete com Ctrl+V → Enter? → vai para trás de um toque.
