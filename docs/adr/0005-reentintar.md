# ADR 0005 — Reentintar o traço em vez de corrigir a imagem

- **Data:** 2026-12-30
- **Situação:** aceita (versão 3 do pipeline)
- **Depende de:** ADR 0001

## Contexto

Até a versão 2 o app corrigia a imagem inteira (gamma, CLAHE, nitidez) e usava
máscaras para proteger fundo e destaque. Medido contra gabarito conhecido, o
resultado contradizia a promessa: texto de ERP saía com contraste 2,7:1 (o mínimo
de leitura é 4,5:1), a zebra saía manchada, a letra ganhava contorno claro, e o
alto contraste apagava valor dentro de caixa colorida.

## Decisão

Separar primeiro o que é fundo, não tocar nele, e mudar só o traço:

    saída = fundo + ganho × (pixel − fundo),  ganho ≥ 1

O ganho é calculado por vizinhança para o texto alcançar uma razão de contraste
WCAG. Garantias com teste: fundo sai com o byte que entrou (G1), nenhum pixel sai
da faixa dos vizinhos (G2), ampliação até 3x e saída até 32 MP (G3).

## Evidência

Laboratório (`backend/bench/laboratorio.py`), versão 2 → versão 3:

| Tela | Contraste | Cor do fundo (ΔE) | Contorno claro |
|---|---|---|---|
| ERP cinza | 2,7 → 6,7 | 5,5 → 0 | 9% → 0 |
| ERP em JPEG | 2,6 → 5,1 | 6,6 → 1,6 | 21% → 0,6% |
| ERP de fundo cinza | 5,3 → 6,9 | 7,2 → 0 | 23% → 0 |
| Editor escuro | 3,0 → 6,4 | 3,9 → 0 | 13% → 0 |

Tesseract lendo 576 valores que passaram por JPEG: algarismos certos 98,1% →
99,7%; valor exato, com pontos e vírgula, 75,3% → 80,9%.

## Consequências

- Texto que já está bom sai como entrou: não há mais "forte demais" por engano.
- A intensidade passa a ter significado: AA, AAA e quase preto.
- Vira obrigatório medir antes de mudar (skill `onca-laboratorio`).
- O fundo precisa ter área lisa. Foto dentro de tela fica praticamente intocada;
  papel fotografado tem modo próprio.
- **Limite conhecido:** as telas de teste são sintéticas. Falta validar com
  prints reais, sem dado pessoal, de Betha, Fiorilli, IPM e afins.

## Alternativas descartadas

| Alternativa | Por que não |
|---|---|
| Ajustar as constantes da versão 2 | o defeito era a ordem: proteger depois de estragar |
| Rede neural de super-resolução | ADR 0001 |
| Binarizar tudo | serrilha, fecha o miolo do 6 e do 8, perde a cor com significado |
