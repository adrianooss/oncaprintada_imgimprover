# Onça Printada

App web que torna legível o print de um sistema contábil para ele entrar como
prova em relatório, prestação de contas ou processo de tribunal de contas.
FastAPI + OpenCV em `backend/`, React + Vite em `frontend/`, Docker Compose.

**A regra que decide quase tudo (R1): o pipeline nunca inventa pixel.** Entre
"mais bonito" e "mais fiel", é fiel. Um 4 que vira 1 é documento adulterado.

## Antes de dizer que acabou

```bash
python scripts/verificar.py            # tudo em paralelo; imprime só o que falhou
python scripts/verificar.py --so lint,api
python scripts/verificar.py --docker   # com a pilha de pé
python scripts/juiz.py                 # mexeu em backend/imagem.py: o OCR piorou?
```

## Onde está o quê

| Vai mexer em | Leia antes |
|---|---|
| qualquer coisa do projeto | skill `onca-printada` (mapa e invariantes R1 em diante) |
| `backend/imagem.py` | skill `onca-laboratorio`: medir antes e depois, sempre |
| o que o app pode ou não fazer com a imagem | skill `evidencia-contabil` |
| tela ou CSS | `.claude/skills/onca-printada/references/bateria.md` |

As skills moram em `.claude/skills/`. `.agents/` e `.codex/` são espelhos
gerados por `python scripts/harness.py`: não edite lá.

## Combinados

- Responda e comente código em português do Brasil.
- Não faça commit nem push sem o usuário pedir.
- Todo defeito corrigido ganha teste que falhava antes (R14). Veja-o falhar.
- O repositório é público: print real, mesmo mascarado, fica em `amostras/`, que o
  Git ignora.
- Dependência nova em runtime no frontend: não (R17). No backend: pergunte.
- Mensagem visível passa por `t()` nos três idiomas (R17b).
