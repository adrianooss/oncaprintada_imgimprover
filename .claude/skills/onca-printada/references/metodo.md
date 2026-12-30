# Método — como trabalhar neste projeto sem queimar contexto

Não é opinião sobre produtividade. Vem de duas fontes: a medição da sessão que
construiu o projeto React de referência do usuário (44,43 M tokens efetivos em
702 turnos, custo atribuído por fase) e a auditoria que produziu os invariantes
daqui.

---

## Os cinco fatos que decidem tudo

| Fato | O número | Consequência operacional |
|---|---|---|
| O que entra cedo custa por muito tempo | a fase de pesquisa foi **35,7%** do custo — 47 arquivos ficaram em contexto por 500+ turnos | material de referência fica **fora** do contexto até a tarefa pedir |
| Decisão tardia é a mais cara | i18n no fim custou **14,7%** do total, reescrevendo 12 componentes prontos | i18n, tema, persistência e fronteira de plataforma nascem no dia 1 |
| Escrita custa 5× leitura | **83,8%** do custo foi escrita e raciocínio | edição cirúrgica > reescrever arquivo |
| Turno de depuração é barato | a fase de bugs teve **3×** mais turnos e custou **menos** | passos curtos e verificados são baratos; despejar arquivo grande é caro |
| Arquitetura boa se paga | empacotar para outra plataforma custou **0,2%** porque nada importava a plataforma direto | fronteira é economia mensurável, não estética |

---

## Regras de contexto

1. **`SKILL.md` curto, `references/` fechado.** Uma skill carrega o SKILL.md em
   toda invocação. O que está em `references/` só entra quando a tarefa pede.
   Se o SKILL.md passar de ~200 linhas, algo desceu para o lugar errado.

2. **Um comando de porta, não uma lista de comandos.** `scripts/verificar.py` existe
   para o agente não precisar descobrir (nem o humano relembrar) qual é a
   sequência. Cada comando que o agente tem de deduzir é um turno.

3. **Edite cirurgicamente; nunca reescreva um arquivo para "adaptar".** Copiar
   arquivo custa quase nada, reescrevê-lo custa 5×. Ao trazer algo de outro
   projeto: copie e aplique patch pequeno.

4. **Leia o pedaço, não o arquivo.** `main.py` e `App.jsx` inteiros são uns 15 K
   tokens que pagam pedágio em todo turno seguinte. O mapa no SKILL.md existe para você ir direto ao trecho.

5. **Verifique com asserção, não com releitura.** Depois de editar, rode o teste.
   Não releia o arquivo para conferir se a edição pegou — a ferramenta teria
   falhado.

6. **Bug vira invariante vira teste.** Um bug corrigido sem teste volta. Um bug
   corrigido com teste e sem número de invariante volta em outra forma. Numere.

---

## Quando um subagente se paga (e quando é prejuízo)

Um subagente parte **a frio**: ele relê o projeto do zero. Num app deste
tamanho, isso normalmente custa mais do que economiza.

**Se paga quando um dos dois vale:**

- **(a) Fan-out grande, retorno pequeno.** A tarefa produz muito lixo de
  contexto — screenshots, dumps de DOM, log de navegador — e o
  que interessa cabe em cinco linhas. O lixo fica fora da sessão principal.
- **(b) O julgamento precisa ser independente.** Quem escreveu o código é o pior
  juiz dele. Um revisor que não viu a implementação sendo escrita acha coisas
  que o autor não acha.

**Não se paga** para: planejar arquitetura, escrever documentação, refatorar,
"pesquisar o codebase" quando a sessão principal já tem o mapa. Nesses casos o
subagente re-deriva o que já está em contexto e devolve algo que você teria
escrito melhor.

Por esse critério este projeto tem dois agentes: `onca-visual` por (a) e
`onca-revisor` por (b). Houve um terceiro, só para rodar a bateria; saiu quando
`scripts/verificar.py` passou a responder em dez linhas. **Antes de criar agente,
veja se um script curto não resolve.**

---

## Ordem de trabalho numa mudança

1. **Ler só o necessário** — use o mapa do SKILL.md.
2. **Escrever o teste que falha** quando for correção de defeito (R14).
3. **Editar cirurgicamente.**
4. **`python scripts/verificar.py`.** Verde. Mexeu na imagem: laboratório e
   `python scripts/juiz.py`.
5. **Bateria visual** se a mudança tocou UI (`references/bateria.md`). Na
   versão 3 ela achou três defeitos com a parte automática toda verde.
6. **Resumir o que mudou percebido pelo usuário**, não o que mudou no código.

---

## Antes de abrir um PR

O CI é outro computador: Linux, outra fonte, nome de pasta diferente e **só** os
arquivos do commit. Ensaie num `python:3.13-slim` com um tar de
`git ls-files -co --exclude-standard`. Na primeira vez isso pegou um teste que
passava no Windows e reprovaria no GitHub.

O repositório é **público**. Confira que não vai print real, nem mascarado, nem
nome, caminho de máquina ou chave.

---

## Ordem de trabalho numa feature nova

Antes de escrever qualquer linha, três perguntas — nesta ordem, porque a
primeira mata a maioria das ideias:

1. **Isso viola R1?** Se a feature sintetiza conteúdo que não estava no
   original, ela não entra. Não importa quão impressionante seja a demo.
2. **Isso precisa nascer traduzível, tematizável ou persistível?** Se sim,
   nasce assim. Retrofit dessas três coisas é o custo de 14,7% documentado
   acima.
3. **Onde isso mora na tela sem competir com o Ctrl+V → Enter?** O caminho de
   4 segundos é o produto. Toda feature nova disputa atenção com ele e a maioria
   deve perder — indo para trás de um toque.

---

## O que não reabrir

Está em `SKILL.md`, seção "O que está decidido". Reabrir decisão fechada é o
custo invisível de uma sessão longa: gasta contexto para chegar na mesma
conclusão. Se houver motivo real para reabrir, escreva o motivo primeiro.
