---
name: evidencia-contabil
description: O domínio por trás do Onça Printada — screenshot de sistema contábil brasileiro usado como prova documental em relatório, prestação de contas, parecer e processo de tribunal de contas. Cobre por que fidelidade vence estética (e por que IA generativa está proibida no caminho da imagem), o que é proveniência de evidência e como registrá-la, o risco de LGPD de guardar print de balancete, o que os ERPs governamentais brasileiros renderizam de errado, e onde a IA entra de forma legítima (conferente e juiz, nunca gerador). Use SEMPRE que a tarefa envolver decidir se uma transformação de imagem é aceitável, propor feature que mexa no conteúdo do resultado, tratar armazenamento ou cache de imagem enviada pelo usuário, redigir texto de interface sobre o que o app faz com a imagem, ou avaliar uso de OCR, super-resolução, upscaling neural, modelo de difusão ou qualquer IA sobre a imagem. Use também ao discutir para quem o produto serve e o que o destinatário do documento exige.
---

# O domínio: print de sistema contábil como prova

## 1. O que o usuário está realmente fazendo

Ele não está "melhorando uma imagem". Está **montando uma peça documental**.

O print sai de um ERP governamental e vai para dentro de um destes lugares:

| Destino | Quem lê | O que acontece se estiver ilegível |
|---|---|---|
| Relatório / parecer técnico | chefia, área jurídica | volta para refazer |
| Prestação de contas ao TCE | analista do tribunal | diligência, prazo, possível glosa |
| Processo administrativo | comissão, defesa | a prova perde valor probatório |
| Nota explicativa de demonstrativo | auditoria, controle interno | ressalva |
| Material didático | aluno | o exemplo não ensina |

Em nenhum deles a pergunta é "ficou bonito?". A pergunta é **"dá para ler o
número, e é o número que estava lá?"**

## 2. A regra que decorre disso (R1)

> **O pipeline nunca sintetiza conteúdo.**

Permitido, porque é função determinística do original: interpolação (Lanczos,
cúbica), filtro (bilateral, NLMeans), correção tonal (gamma, CLAHE), limiar,
nitidez por unsharp mask.

**Proibido no caminho da imagem:** super-resolução neural (Real-ESRGAN, SwinIR e
parentes), inpainting, modelo de difusão, "restauração" por IA generativa,
qualquer coisa que preencha pixel com o que *provavelmente* estaria lá.

O motivo não é purismo técnico. Um modelo generativo, diante de um "4" de 6
pixels de altura, produz o glifo mais plausível — que pode ser "1". O resultado
é convincente, tem aparência de nitidez e **está errado**. Num documento
contábil oficial isso não é um bug de qualidade: é um documento adulterado
apresentado a um órgão de controle. Quem assinou responde.

É por isso que o pipeline limita a ampliação em 3×. Acima disso não há
informação a recuperar — só há invenção plausível.

**O teste do R1:** *"se eu ampliar isto e o número mudar, alguém percebe?"* Se
a resposta é não, a transformação não pode entrar.

## 3. Onde a IA entra de forma legítima

R1 proíbe a IA **gerar pixel**. Não proíbe a IA fazer o que ela faz melhor:
julgar, conferir e explicar.

| Uso | Legítimo? | Por quê |
|---|---|---|
| Escolher modo e intensidade olhando a imagem | **sim** | é decisão sobre parâmetro, não sobre pixel (hoje uma heurística simples resolve) |
| Comparar antes/depois e dizer se piorou | **sim** | juiz, não autor. Detecta zebra suja, halo, destaque dessaturado |
| OCR para tornar o documento pesquisável | **sim** | texto vai ao lado, não por cima. O pixel não muda |
| OCR para **alertar** "este valor ficou com baixa confiança" | **sim, e é o mais valioso** | devolve ao humano a decisão de refazer o print na origem |
| OCR para **substituir** o número renderizado | **não** | vira transcrição sem fé pública disfarçada de imagem original |
| Super-resolução, inpainting, difusão | **não** | R1 |
| Redigir a legenda / descrição do print | sim | é texto, não evidência |

Resumindo: **IA como conferente e juiz, nunca como gerador.** Uma feature de IA
que produz um alerta ("o valor da linha 7 pode estar ilegível") é mais valiosa
para este usuário do que uma que produz uma imagem mais nítida — porque a
primeira ele pode levar ao tribunal e a segunda não.

## 4. Proveniência — o que faz a prova se sustentar

Cada PNG baixado leva, em chunk `tEXt` (R18, ADR 0002):

- **SHA-256 do arquivo original**, completo
- **data e hora** do processamento, com fuso
- **modo e intensidade efetivamente aplicados**
- **fator de escala**
- **versão do pipeline e das bibliotecas** — sem isso, não é reproduzível
- **SHA-256 dos pixels do resultado** — permite provar que ninguém mexeu depois
- **declaração de que nenhum conteúdo foi sintetizado** (o R1 escrito)

**Copiar e colar perde isso:** a área de transferência leva só os pixels. Quem
precisa da procedência baixa o arquivo; a interface avisa.

Isso transforma "melhorei um print" em "apliquei uma transformação documentada
e reproduzível sobre um original identificável". É a diferença entre uma imagem
e uma evidência.

## 5. LGPD — o print é dado pessoal

Um balancete tem CPF, nome de servidor, matrícula, remuneração, credor,
fornecedor, valor. Um empenho tem CNPJ e objeto de contrato. Isso é tratamento
de dados pessoais, e parte é dado sensível por contexto.

Consequências concretas para o código:

- **O cache em disco é o ponto de risco.** Enquanto existir: TTL curto (30 min
  hoje), permissão `0700`, nome validado (**R3**), nunca em volume persistente.
  No compose o `/tmp` é `tmpfs` — some no restart, que é o comportamento certo.
- **Nada de terceiros (R15/R17).** Sem CDN, sem analytics, sem telemetria que
  carregue conteúdo. A CSP do nginx já barra tecnicamente; a regra existe para
  ninguém tentar.
- **Sem conta e sem histórico no servidor** é uma decisão de privacidade, não
  uma limitação. Manter.
- **O histórico morre com a aba.** Persistir foi avaliado e recusado pelo dono do
  produto.
- **A interface deve dizer o que acontece com a imagem.** Uma linha: "a imagem
  fica no servidor por até 30 minutos só para reprocessar, e é apagada depois".

## 6. Por que os ERPs geram prints ruins

Contexto para não reinventar o pipeline. Betha, Fiorilli, IPM, Elotech, GRP e
similares renderizam:

- **texto cinza claro em fundo branco** — legível na tela grande, some no papel
- **zebra de tabela** em `#f7f7f7` — qualquer ajuste global vira listra suja
- **destaque colorido com significado** — verde conferido, amarelo pendente,
  vermelho glosado. Saturar ou dessaturar **muda a informação**
- **densidade alta e fonte pequena**, herança de tela de 1024×768
- **faixas largas e baixas** (1500×243) — não podem ser penalizadas por
  "dimensão pequena" no score de qualidade

Por isso o pipeline separa o fundo antes de tudo e não encosta nele. Detalhe em `onca-printada/references/pipeline.md`.

## 7. Vocabulário — para a interface e para as mensagens

Balancete de verificação · empenho / liquidação / pagamento · restos a pagar
processados e não processados · dívida ativa · fonte e destinação de recursos ·
VPA / VPD · PCASP · MCASP · DCASP · RREO · RGF · prestação de contas · diligência
· glosa · parecer prévio · TCE / TCU / controle interno.

Use os termos certos: quem usa este app reconhece na hora se o texto foi escrito
por quem entende do assunto. "Documento financeiro" é vago; "balancete" é exato.

## 8. Ao avaliar qualquer feature

1. **Ela toca o pixel?** Se sim, ela é determinística a partir do original? Se
   não for, não entra (R1).
2. **Ela guarda a imagem em algum lugar novo?** Então tem prazo, escopo e
   apagamento definidos (§5).
3. **Ela ajuda a defender o documento** perante quem vai lê-lo? Se sim, subiu de
   prioridade — é o que diferencia este app de um filtro de imagem qualquer.
