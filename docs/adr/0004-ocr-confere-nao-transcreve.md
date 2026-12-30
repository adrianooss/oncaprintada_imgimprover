# ADR 0004 — O OCR confere, não transcreve

- **Data:** 2026-08-31
- **Situação:** aceita
- **Depende de:** ADR 0001
- **Invariante:** R21

## Contexto

Texto pequeno demais é o limite duro do produto. A ADR 0001 fecha a saída
óbvia — super-resolução generativa — porque ela inventa o glifo. Sobra a
pergunta prática: **o que o app pode fazer por um número que não dá para ler?**

A resposta honesta é: não pode consertar. Mas pode **avisar**, e o aviso vale
mais do que parece — porque o único conserto real é refazer a captura na
origem, com mais resolução, e só o humano pode fazer isso. Um usuário que
descobre a ilegibilidade ao montar o parecer ainda tem tempo; um que descobre
na diligência do tribunal, não.

## Decisão

O app roda OCR sobre o **resultado processado** e devolve:

- a confiança média de leitura;
- a lista de trechos lidos abaixo de um limite (padrão 70);
- a caixa delimitadora de cada um, para marcar na imagem;
- a marcação separada dos que são **valores numéricos**.

O OCR **não** substitui o número renderizado, não é oferecido para copiar nem
para baixar, e a interface diz explicitamente que o texto reconhecido não
substitui a imagem.

**Motor: Tesseract, local.** Não foi escolha de preferência — foi consequência.
Um modelo com visão exigiria enviar o balancete para um serviço externo, e o
balancete tem CPF, matrícula e remuneração (R15, R16). Só sobrou a opção que
roda dentro do container.

## Justificativa

**Por que conferir e não transcrever.** Um número transcrito por OCR e
apresentado como se fosse o documento é uma transcrição sem fé pública
disfarçada de imagem original. É o mesmo defeito da ADR 0001 por outra porta:
o destinatário não teria como distinguir o que a máquina leu do que o sistema
mostrou. A imagem continua sendo a prova; o OCR é uma opinião sobre ela.

**Por que o alerta é a saída mais valiosa.** O texto reconhecido serve para
busca, o que é conveniente. A marcação do trecho duvidoso muda uma decisão: o
usuário volta ao ERP e refaz o print. Conveniência versus decisão — a segunda
ganha, e por isso a interface abre pela marcação e não pelo texto.

**Por que valores numéricos são destacados.** Num documento contábil, um
cabeçalho mal lido é ruído; um valor mal lido é erro material. A lista ordena
número antes de palavra, e o pior antes do melhor: é a ordem em que o usuário
quer conferir.

**Por que fora do caminho de quatro segundos.** O OCR custa segundos de CPU no
servidor e não interessa em todo processamento — só quando o usuário já decidiu
usar aquele resultado num documento. É botão, não etapa.

## Consequências

**Positivas**

- Fecha o buraco que a ADR 0001 deixa aberto, sem violá-la: nenhum pixel muda.
- A imagem nunca sai do servidor.
- `GET /health` passa a informar `{"ocr": true|false}`, e a rota degrada com
  `503 ocr_indisponivel` — quem roda sem o binário recebe uma mensagem clara em
  vez de um erro genérico.

**Negativas, aceitas**

- A imagem do container cresce ~150 MB (`tesseract-ocr` + `tesseract-ocr-por`).
- **Alerta por confiança pega o que hesitou, não o que errou.** Numa
  verificação real com o container em pé, o Tesseract leu a conta `2.1.1.01`
  como `211.01` — errado — **com confiança alta**, e nenhum alerta disparou.
  Confiança alta não é garantia de leitura correta.

  Isso não invalida a feature: quando o print está de fato ruim, o sinal é
  inequívoco (na mesma verificação, reduzir a imagem a 30% derrubou a
  confiança média de 93,3% para 27,0%, com 39 de 40 trechos marcados). Mas
  proíbe a interface de afirmar que a imagem está certa. Por isso o resumo diz
  **"nenhum trecho duvidoso"** e não "tudo legível" — a primeira é afirmação
  sobre a medição, a segunda seria sobre a imagem — e a nota avisa que o
  reconhecimento pode errar sem hesitar.
- Falso positivo também acontece: um trecho pode ser marcado e estar
  perfeitamente legível. Aceito — o custo é uma conferência a mais; o do falso
  negativo é uma diligência.
- Só português por padrão (`OCR_LANG`). Um balancete em outro idioma pede
  configuração.

## Alternativas descartadas

| Alternativa | Por que não |
|---|---|
| Modelo com visão (API externa) | mandaria balancete com CPF para fora (R15/R16) |
| OCR substituindo o texto na imagem | transcrição sem fé pública disfarçada de original |
| OCR embutido em todo `/enhance` | segundos de CPU em todo processamento, para um dado que interessa em poucos |
| Camada de texto invisível sobre o PNG (como PDF pesquisável) | PNG não tem camada de texto; e um texto invisível "colado" na prova é pior que um visível |
| Não fazer nada e documentar a limitação | o alerta é barato e muda uma decisão real do usuário |

## Referências

- `backend/main.py` — `analisar_dados_ocr` (função pura, testável sem o binário),
  `conferir_leitura`, rota `/conferir`
- `frontend/src/components/Conferencia.jsx`
- `.claude/skills/evidencia-contabil/SKILL.md` §3 — onde a IA entra
- Testes: `test_numeros_ilegiveis_vem_primeiro`,
  `test_conferir_avisa_quando_o_servidor_nao_tem_ocr`,
  `a conferência não se apresenta como transcrição`
