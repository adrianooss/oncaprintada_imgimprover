# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [Não lançado]

- **O limite de taxa continuava um só para todos quando há outro proxy na frente**
  (Caddy, Traefik). O nginx passa a ler o endereço do visitante no
  `X-Forwarded-For`, aceito só quando vem da rede interna.
- As dicas dos botões abriam estreitas, e a de "Conferir leitura" saía cortada no
  topo da tela. Agora têm largura própria e abrem para baixo se faltar espaço.

## [3.0.0] — 2026-12-30

O motor de imagem foi refeito, e pela primeira vez medido contra gabarito.
**O resultado muda** em relação à versão 2 para o mesmo original.

### Imagem

- Reforça só o traço e não encosta no fundo (ADR 0005). Contraste do texto de ERP
  de 2,7:1 para 6,7:1; zebra e destaque saem com a cor exata.
- Sem contorno claro em volta da letra; ampliação nunca passa de 3x (chegava a 3,4x).
- Alto contraste não apaga mais valor dentro de caixa colorida.
- Linha de tabela sai com a cor que entrou e não desbota a letra ao lado.
- Print que passou por JPEG é reconhecido e tratado à parte.
- PNG com transparência não vira mais fundo preto.
- Imagem estreita e muito alta não estoura a memória: saída limitada a 32 MP.

### Integridade

- **Trocar de imagem durante o processamento mostrava o resultado da anterior com
  o nome da nova.** Resposta atrasada agora é descartada. (**R22**)
- Conferência de leitura dizia "nenhum trecho duvidoso" quando não tinha lido
  nada. Agora avisa, e lê telas com grade escura que antes pulava.
- Conferência usa o modo que gerou o resultado e fecha ao trocar de imagem.
- PNG grava o hash dos pixels e as versões das bibliotecas. (**R23**)

### Interface

- Botão Copiar, para colar direto no Word.
- Soltar arquivo fora da área não tira mais o app da tela.
- A divisória da comparação arrasta em cima da imagem, como a dica dizia.
- Lote: mudar o modo permite reprocessar; limite de taxa espera e tenta de novo.
- Resultado restaurado do histórico volta a poder ser conferido.

### Servidor

- Limite de taxa por pessoa, e não um só para todos atrás do nginx.
- JavaScript servido com CSP e `nosniff`, que o nginx descartava em `/assets/`.
- Conferência com tempo máximo; respostas com `no-store`; cache gravado de forma
  atômica.
- Versões fixas no backend; Python 3.13, Node 22, Vitest 4.
- CI passa a esperar pelo healthcheck em vez do nome do container.

### Desenvolvimento

- `scripts/verificar.py`, `scripts/juiz.py`, `scripts/harness.py`, `AGENTS.md`, skill
  `onca-laboratorio`, laboratório de imagem e juiz por OCR.

### Incompatível

- `X-Quality-Warning` traz código em vez de frase; `X-Quality-Strength` saiu;
  `/conferir` não devolve mais o texto lido.

## [2.0.0] — 2026-08-30

Auditoria completa, correção de falhas de segurança e a primeira versão em que
o app se sustenta como ferramenta de prova documental.

### Segurança

- **Deleção arbitrária de arquivos corrigida.** `/enhance-cached?file_hash=../…`
  levava o valor cru do cliente até `os.path.join`, e o caminho expirado era
  removido antes de ser lido — qualquer requisição anônima apagava um arquivo
  do disco do servidor. Exploit reproduzido em sandbox antes da correção.
  Agora `file_hash` precisa casar `^[0-9a-f]{16}$`. (**R3**)
- Barreira contra bomba de descompressão: dimensões conferidas só pelo
  cabeçalho, teto de 40 MP. (**R5**)
- Corpo do upload lido em blocos com abort no limite, em vez de carregado
  inteiro antes de qualquer checagem. (**R5**)
- CORS deixou de ser `*`; passa a ser configurável por `ALLOWED_ORIGINS`, com
  padrão restrito ao desenvolvimento.
- Backend não roda mais como root (uid 10001); filesystem read-only,
  `cap_drop: ALL`, `no-new-privileges`, `/tmp` em tmpfs. (**R13**)
- Porta 8000 publicada só no loopback — antes, o limite de corpo do nginx era
  contornável falando direto com o backend.
- CSP, `X-Content-Type-Options`, `Referrer-Policy` e COOP no nginx.
- Limite de taxa de 60 req/min por IP e teto de 4 pipelines simultâneos.
- Cota de 512 MB no cache, com remoção do mais antigo primeiro.

### Corrigido

- **Build de produção quebrado.** O `args: VITE_API_URL` do compose era
  ignorado porque o Dockerfile não declarava `ARG` — o bundle saía apontando
  para `localhost:8000`, ou seja, para a máquina de quem abrisse o app. O proxy
  `/api` do nginx nunca era usado. (**R12**)
- **Vazamento de memória sem teto.** Nenhum `revokeObjectURL` nos caminhos
  normais e histórico ilimitado; cada resultado segura um PNG de 3–15 MB. Agora
  cada URL tem dono único e o histórico tem teto de 20. (**R6**, **R7**)
- **Event loop bloqueado.** O pipeline OpenCV rodava dentro do `async def` e um
  upload travava todas as requisições, inclusive o `/health`. (**R4**)
- `crypto.randomUUID()` é `undefined` fora de contexto seguro (http em IP de
  LAN) e quebrava o histórico — agora há fallback.
- `<h2>` dentro de `<button>` e `<input type=file>` dentro de `role="button"`:
  HTML inválido que sumia da árvore de acessibilidade. (**R9**)
- Zoom por scroll no lightbox não funcionava — o React registra `wheel` como
  listener passivo, então `preventDefault()` era ignorado e a página rolava
  atrás do diálogo.
- Foco dependia de `requestAnimationFrame`, estrangulado em aba de segundo
  plano. (**R10**)
- Cabeçalho de aviso com acento podia derrubar a resposta com 500 — HTTP só
  carrega latin-1. Agora sai percent-encoded. (**R8**)
- **Deskew do modo scan corrigia para o lado errado**, dobrando a inclinação. E
  usava `minAreaRect` sobre todos os pixels, o que dá ângulo aleatório em
  tabelas. Agora é transformada de Hough com exigência de consenso: sem
  concordância entre as linhas, não gira.
- `cv2.imencode` sem checagem de retorno.
- O aviso "configurações alteradas" não acendia ao trocar o modo com a
  intensidade em `auto`, porque comparava contra o modo **resolvido** em vez do
  **pedido**.
- Nome do download com extensão duplicada.
- Tooltip abria sozinho no foco programático e cobria o cabeçalho —
  `:focus-within` trocado por `:has(:focus-visible)`.
- `restart: unless-stopped` restaurado no compose.

### Adicionado

- **Modo automático de verdade.** Antes resolvia sempre para `color`; agora
  detecta captura de tela, editor de código ou papel fotografado, e expõe o
  motivo em `X-Mode-Reason`. Por decisão de domínio, nunca escolhe P&B nem Alto
  Contraste: descartar informação de uma prova é decisão do humano.
- **Proveniência no resultado.** Chunks `tEXt` no PNG com SHA-256 do original,
  data/hora, modo, intensidade, escala, versão do pipeline e a declaração de
  que nada foi sintetizado — sem alterar um pixel.
- **Processamento em lote.** Até 50 imagens, fila em série com progresso,
  download individual ou pacote `.zip` (escritor próprio, sem dependência).
- **Conferência de leitura (OCR).** Passa o Tesseract pelo resultado e marca na
  imagem os trechos lidos com baixa confiança, destacando os que são valores
  numéricos. **Não transcreve e não substitui nada**: o alerta é o produto,
  porque o único conserto real para texto pequeno demais é refazer a captura na
  origem — e só o humano pode fazer isso. Motor local por consequência das
  regras de privacidade, não por preferência. O resumo diz "nenhum trecho
  duvidoso", nunca "tudo legível": o alerta mede a hesitação do reconhecimento,
  não a correção da leitura. (**R21**, ADR 0004)
- **Prancha A4.** O lote vira documento: uma folha por resultado, com legenda
  de procedência (arquivo, data, tratamento, SHA-256 do original, versão do
  pipeline) e a declaração de não-síntese impressa. Cada folha escolhe retrato
  ou paisagem pela forma da imagem — balancete é faixa larga e baixa, e em
  retrato desperdiçaria dois terços da página. O PDF sai pelo navegador: uma
  biblioteca de PDF rasterizaria a imagem de novo, e recodificar uma prova é o
  que o R1 evita. (**R20**)
- **Versionamento da API.** Todas as rotas respondem em `/v1/…` e na raiz.
  Criar o prefixo depois, com clientes já apontando para a raiz, custaria uma
  migração; agora custou duas linhas.
- `X-Original-SHA256` com o hash completo do original. O `X-File-Hash` de 16
  dígitos é chave de cache e não serve para identificar prova.
- **Comparação sobreposta** com divisória arrastável e operável por teclado.
- **i18n** em português, inglês e espanhol, com detecção pelo navegador,
  preferência persistida e `lang` do documento acompanhando.
- `prefers-reduced-motion` suprime o flash de tela cheia. (WCAG 2.3.3)
- Log estruturado em JSON — nunca registra conteúdo nem nome de arquivo.
- Healthcheck no compose e `depends_on: service_healthy`.
- Manifest, `<meta description>`, Open Graph e `theme-color`.
- LICENSE (MIT), que o README já prometia.
- CI no GitHub Actions: pytest, bateria do frontend e verificação de que o
  container não roda como root e o bundle não embute `localhost`.
- **Erros com código legível por máquina.** A interface tem três idiomas e o
  backend respondia só em português — um usuário em espanhol recebia o erro no
  idioma errado. Agora cada erro carrega `codigo` e `dados`, e o frontend
  traduz; a mensagem em pt-BR segue como rede de segurança para código novo.
- Plural de verdade em pt/en/es: uma chave `<chave>_um` cobre o caso de 1
  ("1 item", não "1 items").
- `X-Mode-Reason` passou a ser **código** em vez de frase. Com a interface em
  inglês, o badge misturava os dois idiomas. (**R17c**)
- Timer do flash cancelado no desmonte — antes ficava vivo mexendo em
  componente já desmontado.
- **214 testes** onde não havia nenhum: 82 no backend, 132 no frontend.
  Cada teste de segurança corresponde a uma falha confirmada.

### Modificado

- `App.jsx` saiu de 640 linhas monolíticas para orquestração + componentes,
  hooks e libs separados.
- `logo.png`: 473 KB → 44 KB (−91%), sem perda visível.
- gzip, cache de assets imutáveis e `proxy_read_timeout` no nginx.
- O modo `scan` declara `X-Image-Strength: n/a` em vez de ecoar um valor que
  ignora.

---

## [1.x] — anterior

Versão inicial: pipeline de imagem com 7 melhorias iterativas, interface com
tema da onça, histórico de sessão sem persistência.
