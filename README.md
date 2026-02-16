# Onca Printada

Aplicacao web para melhorar a qualidade de screenshots de sistemas contabeis, balancetes, empenhos, notas fiscais e documentos financeiros.

Otimizado para capturas de tela de ERPs e sistemas web onde numeros e tabelas precisam ficar legiveis.

## Funcionalidades

- **4 modos de processamento**: Colorido, Preto & Branco, Alto Contraste (WCAG), Scan de Papel
- **3 niveis de intensidade**: Leve, Media, Forte
- **Ctrl+V direto**: cole um print screen e processe imediatamente
- **Drag & drop**: arraste imagens para a area de upload
- **Lightbox**: clique em qualquer imagem para visualizar em tela cheia
- **Acessibilidade WCAG 2.2**: tooltips acessiveis, focus trap, aria-live, skip link, alto contraste

## Stack

| Componente | Tecnologia |
|------------|-----------|
| Backend | Python 3.11+ / FastAPI / OpenCV / Pillow |
| Frontend | React 19 / Vite |
| Deploy | Docker Compose |

## Como rodar

### Desenvolvimento (dois terminais)

```bash
# Terminal 1 - Backend
cd backend
pip install -r requirements.txt
uvicorn main:app --reload

# Terminal 2 - Frontend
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

## Uso rapido

1. Abra o app no navegador
2. Tire um print screen (Win+Shift+S ou PrtSc)
3. Cole com **Ctrl+V** na pagina
4. Pressione **Enter** (o botao Melhorar ja esta focado)
5. Clique na imagem melhorada para ver em tela cheia
6. Clique em **Download** para salvar

## Modos de processamento

### Colorido
Mantem as cores originais. Ideal para screenshots de sistemas web com highlights coloridos (verde, amarelo, lilas). Processa apenas o canal de luminancia (LAB), preservando 100% da saturacao.

### Preto & Branco
Remove cores para leitura mais limpa. Inclui deteccao seletiva de texto cinza claro (comum em ERPs) que e escurecido automaticamente para ficar legivel.

### Alto Contraste
Modo de acessibilidade (WCAG 1.4.3). Produz texto escuro sobre fundo branco puro com maximo contraste. Ideal para usuarios com baixa visao ou para impressao.

### Scan de Papel
Para fotos ou scans de documentos impressos. Usa binarizacao adaptativa + correcao de rotacao. Nao recomendado para screenshots de tela.

## Pipeline tecnico

```
Screenshot → Upscale (Lanczos) → Bilateral Filter → Gamma Correction
          → CLAHE (canal L) → Deteccao de texto claro → Sharpen (unsharp mask)
```

Diferenciais em relacao a pipelines genericos:
- **Bilateral filter** ao inves de NLMeans (preserva bordas de texto renderizado)
- **Gamma correction** ao inves de CLAHE pesado (escurece meios-tons sem afetar branco)
- **Deteccao seletiva de texto claro** (pixels 100-220 proximos de fundo branco sao escurecidos)
- **Processamento so no canal L** em modo colorido (canais A/B de cor intocados)

## Estrutura

```
oncaprintada_imgimprover/
├── docker-compose.yml
├── .gitignore
├── README.md
├── backend/
│   ├── main.py              # FastAPI + pipelines de processamento
│   ├── requirements.txt
│   └── Dockerfile
└── frontend/
    ├── src/
    │   ├── App.jsx           # Componente principal
    │   ├── App.css           # Estilos (tema onca)
    │   ├── index.css         # Globais + tooltips + skip link
    │   └── main.jsx
    ├── public/
    │   └── logo.svg          # Logo olho de onca
    ├── .env
    ├── nginx.conf
    ├── Dockerfile
    └── package.json
```

## Acessibilidade (WCAG 2.2)

- Labels explicitos (`htmlFor`) em todos os controles
- Tooltips com `role="tooltip"` + `aria-describedby`, visiveis no focus
- Upload zone navegavel por teclado (`role="button"`, Enter/Space)
- Lightbox com `role="dialog"`, `aria-modal`, focus trap, restauracao de focus
- `aria-live="polite"` para status de processamento
- `role="alert"` para mensagens de erro
- Skip link para conteudo principal
- Paineis com `role="region"` + `aria-label`
- Contraste minimo 4.5:1 em todo texto
- Target size minimo 24x24px em interativos

## API

### `POST /enhance`

| Parametro | Tipo | Default | Opcoes |
|-----------|------|---------|--------|
| `file` | Upload | obrigatorio | PNG, JPEG, WebP, BMP |
| `mode` | Query | `color` | `color`, `bw`, `highcontrast`, `scan` |
| `strength` | Query | `medium` | `light`, `medium`, `heavy` |

Retorna imagem PNG com headers:
- `X-Image-Width` / `X-Image-Height`: dimensoes do resultado
- `X-Image-Mode`: modo utilizado

### `GET /health`

Retorna `{"status": "ok"}`.

## Licenca

MIT
