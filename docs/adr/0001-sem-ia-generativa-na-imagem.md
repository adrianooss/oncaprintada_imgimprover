# ADR 0001 — Nenhuma IA generativa no caminho da imagem

- **Data:** 2026-08-30
- **Situação:** aceita
- **Invariante:** R1

## Contexto

O Onça Printada melhora screenshots de sistemas contábeis. A tentação técnica
óbvia é usar super-resolução neural (Real-ESRGAN, SwinIR, modelos de difusão)
para recuperar texto pequeno: o resultado é visivelmente mais nítido que
qualquer interpolação clássica, e a demonstração impressiona.

O destino do resultado, porém, não é uma galeria. É o interior de um parecer
técnico, uma prestação de contas ao TCE, um processo administrativo — peças em
que o número **é** a informação e em que a peça pode ser questionada.

## Decisão

O pipeline **nunca sintetiza conteúdo**.

**Permitido**, porque é função determinística do original: interpolação
(Lanczos, cúbica), filtro (bilateral, NLMeans), correção tonal (gamma, CLAHE),
limiarização, nitidez por unsharp mask.

**Proibido no caminho da imagem**: super-resolução neural, inpainting, modelos
de difusão, "restauração" generativa, qualquer coisa que preencha pixel com o
que *provavelmente* estaria lá.

Como consequência direta, `smart_upscale` limita a ampliação a **3×**.

A IA é usada, mas do outro lado da mesa: escolher parâmetro, comparar
antes/depois, alertar sobre baixa confiança de leitura. **Conferente e juiz,
nunca geradora.**

## Justificativa

Um modelo generativo, diante de um "4" com 6 pixels de altura, produz o glifo
mais plausível dado o treino. Esse glifo pode ser "1". O resultado é
convincente, tem aparência de nitidez e está errado.

Num documento contábil oficial isso não é um defeito de qualidade — é um
documento adulterado apresentado a um órgão de controle. Quem assina o parecer
responde por ele, e não terá como saber que o número mudou: a saída generativa
não parece um erro, parece uma imagem melhor.

O teste operacional: *"se eu ampliar isto e o número mudar, alguém percebe?"*
Se a resposta é não, a transformação não pode entrar.

## Consequências

**Positivas**

- O resultado é reproduzível: mesmos bytes de entrada e mesma versão do
  pipeline produzem a mesma saída. Isso viabiliza a proveniência (ADR 0002).
- O produto ganha um argumento defensável que nenhum "melhorador de imagem com
  IA" pode oferecer: a garantia de que nada foi inventado.
- Sem dependência de modelo, GPU ou serviço externo. O backend roda em CPU
  modesta e a imagem nunca sai do servidor do usuário.

**Negativas, aceitas**

- Texto muito pequeno permanece ilegível. Não há conserto — e essa é a resposta
  honesta. A mitigação certa é o app **avisar** que ficou ilegível, para o
  usuário refazer o print na origem com mais resolução.
- O resultado é menos impressionante lado a lado com um upscaler neural. Aceito:
  o público-alvo prefere um número correto a um número bonito.

## Alternativas descartadas

| Alternativa | Por que não |
|---|---|
| Super-resolução neural no caminho principal | risco de alterar o conteúdo (o núcleo desta ADR) |
| Super-resolução como opção desligada por padrão | o usuário não tem como auditar o resultado; oferecer a opção já implica que ela é aceitável para o fim |
| Modo generativo com marca d'água "não é original" | uma marca d'água não impede o número errado de ser lido e transcrito |
| OCR substituindo o texto renderizado | vira transcrição sem fé pública disfarçada de imagem original |

## Referências

- `.claude/skills/evidencia-contabil/SKILL.md` — o domínio por trás desta decisão
- `.claude/skills/onca-printada/references/pipeline.md` — o teto de 3× no código
- ADR 0002 — proveniência, que só é possível porque o pipeline é determinístico
