---
name: onca-laboratorio
description: Método de medição da qualidade de imagem do Onça Printada. Use SEMPRE antes de alterar qualquer número, filtro, modo ou etapa de backend/imagem.py, ao investigar reclamação de resultado ruim ("ficou borrado", "o número sumiu", "mudou a cor", "ficou claro demais"), ao comparar duas versões do pipeline, ao avaliar ideia nova de melhoria de imagem e ao subir a versão do OpenCV ou do NumPy. Traz o laboratório com gabarito conhecido (dígitos lidos, contraste WCAG, cor do fundo e do destaque, halo), o protocolo antes/depois e as armadilhas que já deram resultado falso aqui.
---

# Laboratório de imagem

"Ficou melhor" é medida, não impressão. O laboratório desenha telas de ERP cujo
texto e cores exatas são conhecidos, passa pelo pipeline e compara com o gabarito.

```bash
cd backend
.venv/Scripts/python.exe -m bench.laboratorio                      # contra bench/base.json
.venv/Scripts/python.exe -m bench.laboratorio --imagens <pasta>    # salva antes/depois
.venv/Scripts/python.exe -m bench.laboratorio --so jpeg            # um caso só
.venv/Scripts/python.exe -m bench.laboratorio --exigir             # o piso que o CI cobra
```

## O que cada coluna pergunta

| Medida | Pergunta | Piso |
|---|---|---|
| `digitos` | cada algarismo ainda se parece mais com ele mesmo do que com os outros nove? | 100 |
| `margem` | com que folga? (percentil 10; cai antes de `digitos` cair) | 0,06 |
| `contraste` | razão WCAG do texto mais fraco da tela | 4,5 |
| `fundo` | o branco e a zebra saíram com a mesma cor? (ΔE) | 0,5 |
| `destaque` | o verde do "conferido" continua o mesmo verde? (ΔE) | 0,5 |
| `halo` | apareceu contorno claro em volta da letra? (%) | 0,5 |
| `traco` | espessura contra o gabarito; muito acima de 1 é letra engordada | — |
| `ms` | tempo; ruidoso, só vale diferença grande | — |

No caso de JPEG o piso de cor é "não piorar o que chegou".

## O segundo juiz

O laboratório julga com a própria régua. O juiz põe o Tesseract para ler cada
valor, antes e depois, e diz se piorou (uns 40 s; precisa do Docker):

```bash
python scripts/juiz.py                    # contra o último commit
python scripts/juiz.py --contra <motor>   # contra outro imagem.py
```

**Obrigatório em toda mudança de `backend/imagem.py`, mesmo com tudo verde.** Uma
correção de mancha passou em todos os testes e no laboratório e fez o Tesseract errar
14 valores a mais. Antes disso ele já tinha achado a grade clara saindo quase
preta e a conferência dizendo "nenhum trecho duvidoso" sem ter lido nada.

- `algarismos` pesa mais que `valor exato`: ponto perdido se nota, dígito trocado não.
- **Escolha numa amostra, confirme em outra.** Com 288 campos a versão antiga
  parecia melhor; em telas novas perdeu. Diferença abaixo de uns 2% é acaso.

## Protocolo

1. **Meça antes.** `--json <arquivo>` numa pasta temporária.
2. **Escreva a hipótese** em uma linha: qual coluna, de qual caso, vai mudar.
3. **Mude uma coisa só.** Para comparar valores, rode as variantes em paralelo.
4. **Compare com `--contra <arquivo>`.** Melhorar um caso e piorar outro não é
   melhoria: ache a condição que separa os dois.
5. **Olhe a imagem**, ampliada, em pelo menos dois casos e em `highcontrast`.
   Número bom com imagem feia já aconteceu.
6. **Tente quebrar.** Qual tela real não está nos casos? Acrescente em `casos()`.
7. **Rode o juiz** (acima). Piorou: volte ao passo 4.
8. **Vire teste** em `backend/tests/test_imagem.py` o que foi aprendido, e veja-o
   falhar na versão ruim. Um deles já passou nas duas e não provava nada.
9. Mudou o resultado de propósito: grave a base com `--json bench/base.json`,
   suba `PIPELINE_VERSION` em `backend/main.py` e registre no CHANGELOG.

## Armadilhas que já enganaram aqui

- **O instrumento estava errado antes do pipeline.** A Pillow arredonda o avanço
  de cada letra; em 13 px o gabarito saía desalinhado e acusava erro inexistente.
  Se um caso cai de repente, desconfie primeiro da régua.
- **A hipótese óbvia estava invertida.** "O ponto some porque alisamos demais":
  alisar menos derrubou a leitura de 84% para 70%.
- **Conserto que não muda o número não era a causa.** Imprima os valores de um
  pixel dentro do defeito antes do segundo palpite.
- **Sujeira e letra têm a mesma força.** O eco do JPEG na borda da caixa vale 11
  de L*; o ponto de milhar também. Nenhum limiar separa os dois. O que separa é o
  **lugar**: o eco só existe a até 8 px (um bloco) de onde o fundo muda de cor.
- **Conserto do miolo quebra a quina.** Mediana arredonda canto. Olhe as quatro
  quinas da caixa, ampliadas, em JPEG de qualidade 55, 60 e 75.
- **A fonte do sistema muda o número.** No Linux o laboratório usa outra letra.
  Antes de baixar um piso, compare com `sem_tratar`: se o original já reprova, o
  problema é a régua (foi assim com a Liberation).
- **Corte seco rói o traço.** Todo limiar aplicado pixel a pixel falha letra fina.
  Use rampa e olhe a vizinhança.
- **Chuvisco de JPEG imita estrutura.** Uma palavra inteira já passou por linha
  de tabela. Teste toda ideia nova no `erp_jpeg`.
- **Linha de grade a 3 px do texto** contamina qualquer estatística local.
- **O caso é sintético.** Fica devendo print real de ERP. Quando houver, sem dado
  pessoal, ele vale mais que todos estes juntos.

## Limites que não são defeito

- "1" fino que sai um pouco mais claro: o ERP já o desenhou dividido entre duas
  colunas de pixel. Escurecer mais que isso é inventar traço (R1).
- Acima de 3x não há o que recuperar. A resposta certa é pedir outro print.
