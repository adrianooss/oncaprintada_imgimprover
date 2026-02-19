# Onça Printada

> **Experimento de Vibe Coding** — Este projeto foi inteiramente desenvolvido com [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (Anthropic), utilizando a abordagem de *vibe coding*: o desenvolvedor descreve a intenção em linguagem natural e a IA implementa, itera e refina o código em tempo real. Desde a arquitetura do backend até o design do logo, tudo foi construído em sessões conversacionais de pair-programming humano + IA.

Aplicação web para melhorar a qualidade de screenshots de sistemas contábeis brasileiros — balancetes, empenhos, notas fiscais, decretos e documentos financeiros.

Otimizado para capturas de tela de ERPs governamentais e sistemas web onde números, tabelas e textos precisam ficar legíveis em relatórios oficiais.

## Funcionalidades

### Processamento inteligente de imagem
- **6 modos**: Automático, Colorido, Preto & Branco, Alto Contraste, Texto/Código, Scan de Papel
- **4 níveis de intensidade**: Automática, Leve, Média, Forte
- **Detecção automática de qualidade**: analisa dimensões, contraste, nitidez e presença de texto claro para ajustar o processamento
- **Máscaras de proteção**: preserva destaques coloridos (chroma mask) e linhas alternadas de tabelas (background mask)
- **Upscaling inteligente**: ampliação em múltiplos passes para imagens pequenas, mantendo nitidez do texto
- **Cache server-side**: reprocessar com configurações diferentes não exige re-upload (SHA-256, TTL 30min)

### Interface
- **Ctrl+V direto**: cole um print screen e processe imediatamente
- **Melhoria automática (Auto)**: com checkbox ativado, ao colar o processamento inicia sozinho
- **Efeito visual de onça**: flash com padrão de pelo de onça-pintada ao processar
- **Drag & drop**: arraste imagens para a área de upload
- **Lightbox com zoom**: scroll para zoom, arrastar para mover, duplo-clique para 250%
- **Download PNG**: imagem melhorada pronta para relatórios

### Acessibilidade (WCAG 2.2 AA)
- Heading hierárquico (`<h1>` visually hidden + semântica correta)
- Labels explícitos (`htmlFor`) em todos os controles
- Tooltips com `role="tooltip"` + `aria-describedby`, visíveis no focus
- Upload zone navegável por teclado (`role="button"`, Enter/Space)
- Lightbox com `role="dialog"`, `aria-modal`, focus trap completo (close + zoom buttons), restauração de focus
- `aria-live="polite"` para status de processamento
- `role="alert"` para mensagens de erro
- `role="progressbar"` com `aria-valuemin`/`aria-valuemax` para barra de carregamento
- Skip link para conteúdo principal com outline visível
- Contraste mínimo 4.5:1 em todo texto interativo
- Target size mínimo 24×24px em elementos interativos

## Stack

| Componente | Tecnologia |
|------------|-----------|
| Backend | Python 3.11+ / FastAPI / OpenCV / NumPy / Pillow |
| Frontend | React 19 / Vite 7 |
| Deploy | Docker Compose (nginx + uvicorn) |

## Como rodar

### Desenvolvimento (dois terminais)

```bash
# Terminal 1 — Backend
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# Terminal 2 — Frontend
cd frontend
npm install
npm run dev
```

O frontend roda em `http://localhost:5173` e o backend em `http://localhost:8000`.

### Docker

```bash
docker-compose up --build
# Frontend: http://localhost:3000
# Backend:  http://localhost:8000
```

## Uso rápido

1. Abra o app no navegador
2. Tire um print screen (`Win+Shift+S` ou `PrtSc`)
3. Cole com **Ctrl+V** na página
4. Pressione **Enter** (o botão "Melhorar" já está focado) — ou ative **Auto** para processamento automático ao colar
5. Clique na imagem melhorada para ver em tela cheia com zoom
6. Clique em **Download** para salvar como PNG

## Modos de processamento

| Modo | Uso ideal | Técnica |
|------|-----------|---------|
| **Automático** | Qualquer screenshot | Detecta qualidade e escolhe modo/intensidade |
| **Colorido** | Sistemas com highlights (verde, amarelo, lilás) | Processa apenas canal L (LAB), preserva 100% da saturação |
| **Preto & Branco** | Leitura limpa de tabelas | Remove cores + escurece texto cinza claro de ERPs |
| **Alto Contraste** | Acessibilidade / impressão | Texto escuro sobre fundo branco puro (WCAG 1.4.3) |
| **Texto/Código** | CSVs, editores, terminais | Bilateral mínimo, gamma suave, sem CLAHE, sharpen preciso |
| **Scan de Papel** | Fotos/scans de documentos | Binarização adaptativa + correção de iluminação |

## Pipeline técnico

```
Entrada → Análise de qualidade → Seleção automática de modo/intensidade
       → Smart Upscale (1-3 passes conforme escala)
       → Bilateral Filter (preserva bordas de texto)
       → Gamma Correction protegida (chroma mask + bg mask)
       → CLAHE protegido no canal L (exceto modo texto)
       → Detecção seletiva de texto claro → Sharpen (unsharp mask)
       → Saída PNG
```

### Diferenciais técnicos
- **Chroma mask**: detecta pixels com alta cromaticidade (LAB) e os protege do processamento — preserva highlights coloridos de sistemas contábeis
- **Background protection mask**: identifica regiões uniformes (linhas alternadas de tabelas) e reduz intensidade do processamento nessas áreas
- **Smart upscale**: escala ≤2× usa Lanczos direto; 2-4× usa dois passes; >4× limita a 3× para evitar artefatos
- **Modo texto**: pipeline especializado com bilateral mínimo, gamma suave, sem CLAHE e sharpen preciso — ideal para CSVs e editores de código
- **Processamento no canal L**: em modo colorido, apenas luminância é alterada (canais A/B intocados)

## Identidade visual

- **Logo**: a letra "O" é o olho de uma onça-pintada; o cedilha do "Ç" é o rabo com manchas pretas; texto em dourado sobre fundo escuro
- **Favicon**: close-up do olho da onça (SVG vetorial)
- **Paleta**: tons de âmbar, creme e marrom escuro inspirados na pelagem da onça-pintada brasileira (*Panthera onca*)
- **Efeito flash**: ao processar uma imagem, um overlay com padrão de pelo de onça (rosetas âmbar) aparece brevemente

## Estrutura do projeto

```
doc-enhancer/
├── docker-compose.yml
├── .gitignore
├── README.md
├── backend/
│   ├── main.py                # FastAPI + pipeline de processamento
│   ├── requirements.txt       # fastapi, uvicorn, opencv, pillow, numpy
│   └── Dockerfile
└── frontend/
    ├── src/
    │   ├── App.jsx            # Componente principal (upload, enhance, lightbox)
    │   ├── App.css            # Estilos (tema onça, flash, auto-enhance)
    │   ├── index.css          # Globais, variáveis CSS, tooltips, skip link
    │   └── main.jsx           # Entry point React
    ├── public/
    │   ├── logo.png           # Logo principal (O=olho, Ç=rabo pintado)
    │   ├── favicon.svg        # Ícone da aba (olho da onça)
    │   └── vite.svg
    ├── index.html             # HTML base (lang="pt-BR", favicon)
    ├── .env                   # VITE_API_URL
    ├── nginx.conf             # Proxy reverso para produção
    ├── Dockerfile
    └── package.json
```

## API

### `POST /enhance`

Processa uma imagem e retorna PNG melhorado.

| Parâmetro | Tipo | Default | Opções |
|-----------|------|---------|--------|
| `file` | Upload | obrigatório | PNG, JPEG, WebP, BMP |
| `mode` | Query | `auto` | `auto`, `color`, `bw`, `highcontrast`, `text`, `scan` |
| `strength` | Query | `auto` | `auto`, `light`, `medium`, `heavy` |

Headers de resposta:
- `X-Image-Width` / `X-Image-Height` — dimensões do resultado
- `X-Image-Mode` / `X-Image-Strength` — modo e intensidade efetivamente aplicados
- `X-Quality-Score` — score de qualidade da imagem original (0.0–1.0)
- `X-Quality-Warning` — aviso se a qualidade for muito baixa
- `X-Scale-Factor` — fator de ampliação aplicado
- `X-File-Hash` — hash SHA-256 para cache
- `X-Processing-Time-Ms` — tempo de processamento em milissegundos

### `POST /enhance-cached`

Reprocessa uma imagem já cacheada (sem re-upload).

| Parâmetro | Tipo | Default |
|-----------|------|---------|
| `file_hash` | Query | obrigatório |
| `mode` | Query | `auto` |
| `strength` | Query | `auto` |

### `POST /analyze`

Analisa a qualidade de uma imagem sem processá-la.

### `GET /health`

Retorna `{"status": "ok"}`.

## Sobre o desenvolvimento

Este projeto é um experimento de **vibe coding** — uma abordagem onde o desenvolvedor guia a IA descrevendo intenções, avaliando resultados e iterando através de conversa natural.

**Ferramentas utilizadas:**
- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (CLI) — agente de desenvolvimento da Anthropic
- Modelo: Claude Sonnet / Opus (Anthropic)

**O que foi feito via vibe coding:**
- Arquitetura completa (FastAPI + React + Docker)
- Pipeline de processamento de imagem com OpenCV (7 melhorias iterativas baseadas em testes reais com 19 screenshots)
- Design da interface com tema visual da onça-pintada
- Acessibilidade WCAG 2.2 AA auditada e corrigida
- Logo SVG vetorial (olho de onça como "O", cedilha como rabo pintado)
- Favicon, efeito flash, auto-enhance, lightbox com zoom
- Toda documentação e README

Nenhuma linha de código foi escrita manualmente — todo o desenvolvimento foi conduzido via conversação com o Claude Code.

## Licença

MIT
