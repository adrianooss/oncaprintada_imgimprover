# ADR 0002 — Proveniência gravada no próprio PNG

- **Data:** 2026-08-30
- **Situação:** aceita
- **Depende de:** ADR 0001

## Contexto

Até a versão 1.x o download era um PNG anônimo. Quem recebia o arquivo — o
analista do tribunal, o revisor do parecer, o auditor — não tinha como saber de
que original ele veio, quando foi gerado, nem o que foi feito com a imagem.

Para uma peça que sustenta uma afirmação, isso é uma lacuna: a imagem afirma
algo sobre um sistema, mas não se sustenta sozinha.

## Decisão

Todo resultado carrega, em chunks `tEXt` do PNG:

| Campo | Conteúdo |
|---|---|
| `OncaOriginalSHA256` | hash do arquivo enviado |
| `OncaProcessadoEm` | ISO 8601 em UTC |
| `OncaModo`, `OncaIntensidade` | o que foi efetivamente aplicado |
| `OncaEscala`, `OncaDimensaoOriginal` | fator e dimensões de origem |
| `Software` | `Onca Printada <PIPELINE_VERSION>` |
| `OncaPixelsSHA256` | hash dos pixels do resultado, sem os metadados |
| `OncaBibliotecas` | versões de OpenCV e NumPy usadas |
| `OncaDeclaracao` | texto afirmando transformação determinística e ausência de síntese |

O `PIPELINE_VERSION` sobe a cada mudança que altere o resultado percebido.

**O que NÃO entra:** nome do arquivo, caminho, IP, identificação do usuário.
Nome de arquivo de balancete costuma conter matrícula ou CPF, e o metadado
viaja junto com a imagem para fora. Há teste que garante isso
(`test_proveniencia_nao_vaza_nome_de_arquivo`).

## Justificativa

**Por que dentro do PNG e não num arquivo ao lado.** Um sidecar `.json` se
perde no primeiro encaminhamento de e-mail. O chunk `tEXt` viaja com a imagem,
é invisível para quem só a olha, e **não altera um único pixel**.

**Por que a versão do pipeline importa.** Sem ela, "modo colorido, intensidade
média" não identifica uma transformação: as constantes mudam entre versões.
Prova irreproduzível vale menos que prova reproduzível.

**Por que isso só é possível com a ADR 0001.** Proveniência de um pipeline
generativo seria teatro: o hash do original não permitiria reconstruir a saída,
porque a saída depende de amostragem. Determinismo é o que dá sentido ao
registro.

## Consequências

**Positivas**

- Qualquer pessoa com o arquivo original pode reprocessar na mesma versão e
  comparar o `OncaPixelsSHA256`. (Comparar o arquivo inteiro byte a byte, como
  esta ADR dizia, nunca funcionaria: a data muda.) A afirmação "esta imagem veio daquele print, sem adulteração" é
  verificável, não confiada.
- Diferencial defensável de produto, a custo baixo.
- A declaração escrita chega a quem vai ler o documento, não só a quem
  desenvolve.

**Negativas, aceitas**

- **Mesmos pixels exige mesmas bibliotecas.** As versões são fixas em
  `backend/requirements.txt` e gravadas no PNG. Conferido entre Windows e Docker
  na mesma máquina; outro processador pode arredondar diferente, e aí a conferência
  é por diferença mínima, não por hash.
- Copiar e colar a imagem leva só os pixels: a procedência fica no arquivo baixado.
- Metadado não é assinatura: quem tem o arquivo pode editá-lo. Isto documenta
  procedência, **não** autentica. Assinatura criptográfica exigiria uma chave e
  uma autoridade — fora do escopo de uma ferramenta sem conta.
- Alguns editores de imagem descartam chunks `tEXt` ao re-salvar. Perda
  silenciosa e aceitável: a alternativa (carimbo visível na imagem) alteraria o
  conteúdo, violando a ADR 0001.
- A codificação passou de `cv2.imencode` para Pillow, um pouco mais lenta.
  Irrelevante ao lado do pipeline.

## Alternativas descartadas

| Alternativa | Por que não |
|---|---|
| Carimbo visível na imagem | altera o conteúdo da prova (ADR 0001) |
| Sidecar `.json` obrigatório | se separa da imagem no primeiro encaminhamento |
| Assinatura criptográfica | exige chave e autoridade; incompatível com "sem conta, sem servidor" |
| Registro em servidor com número de protocolo | criaria banco de dados de prints de balancete — exatamente o que a decisão de privacidade evita |

## Referências

- `backend/main.py` — `montar_proveniencia`, `encode_png`
- `.claude/skills/evidencia-contabil/SKILL.md` §4
- Testes: `test_resultado_carrega_proveniencia_completa`,
  `test_proveniencia_declara_ausencia_de_sintese`,
  `test_proveniencia_nao_vaza_nome_de_arquivo`
