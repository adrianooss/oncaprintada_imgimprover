# Estudo: anexar PDF

- **Data:** 2026-12-30
- **Situação:** proposta, aguardando decisão. Nada disto está no produto.
- **Base:** protótipo medido fora do repositório, com o motor da versão 3.

## Resposta curta

Dá para fazer, e o caminho certo **não** é transformar as páginas em imagem. É
abrir o PDF, achar as **imagens que estão dentro dele** e melhorar só elas.

- **Etapa 1:** o PDF entra no lote; cada print e cada página escaneada viram um item.
- **Etapa 2:** o PDF volta inteiro, com o texto original e só as imagens trocadas.

Recomendo as duas, nesta ordem. A etapa 1 já resolve sozinha boa parte do uso.

## Os três PDFs que existem na vida real

| Tipo | Exemplo | O que o app deve fazer |
|---|---|---|
| **Relatório com print colado** | parecer feito no Word | melhorar o print, não encostar no texto |
| **Escaneado** | decreto assinado e digitalizado | cada página é uma imagem: modo papel |
| **Digital** | relatório exportado do ERP | **nada**: a letra já é vetor e amplia sem perder. Avisar isso |

A triagem é automática e barata: contar letras e somar a área das imagens de cada
página levou de 1,5 a 3,9 ms por página.

## O que foi medido

**1. Extrair a imagem é melhor que fotografar a página.** O mesmo print, colado
num relatório, seguiu os dois caminhos e passou pela régua do laboratório:

| Caminho | Folga na leitura dos dígitos | Contraste |
|---|---|---|
| extrair a imagem embutida | **0,132** | **6,71** |
| fotografar a página a 150 dpi | 0,128 | 6,02 |
| fotografar a página a 200 dpi | 0,079 | 5,98 |
| fotografar a página a 300 dpi | 0,094 | 5,38 |

A imagem extraída saiu **idêntica, pixel a pixel**, ao print original. Fotografar
reamostra tudo antes de começar, e 300 dpi não salva.

**2. PDF entra, PDF sai funciona.** Num relatório de 20 páginas, a troca das
imagens deixou o texto pesquisável intacto em todas elas (38 → 192 KB). As
páginas do teste repetiam a mesma imagem; o custo real é o de uma imagem por
print, algo como 0,2 a 0,3 s cada.

**3. Transformar PDF digital em imagem destrói o documento.** Uma página do teste
perderia 1.608 letras pesquisáveis. Isso tem consequência: a
[Instrução de Serviço 27/2011 do TCE-PR](https://www.tce.pr.gov.br/data/files/75/D4/53/43/92F69910F68D4499249419A8/Instrucao%20de%20Servico%20n%20272011.pdf)
pede PDF/A **pesquisável** de até 30 MB. A norma é antiga e cada tribunal tem a
sua, então confirme a do seu estado; o risco é o mesmo em qualquer uma.

## Com que biblioteca

| Opção | A favor | Contra | Veredito |
|---|---|---|---|
| **pypdfium2** (PDFium, do Chrome) | licença BSD/Apache, 8 MB, rápido | não aceita uso simultâneo por várias threads | **sim**, para ler |
| **pikepdf** (qpdf) | troca a imagem sem tocar no resto | mais uma dependência | **sim**, só na etapa 2 |
| PyMuPDF | faz as duas coisas | [AGPL ou licença paga](https://artifex.com/licensing); o projeto é MIT | não |
| PDF.js no navegador | o PDF nem sairia da máquina | quebra a regra de zero dependência no frontend (R17) e já executou [JavaScript vindo do PDF](https://github.com/advisories/GHSA-wgrm-67xf-hhpq) | não |

## O risco de verdade é segurança

PDF é um formato muito mais perigoso que PNG. Só em 2026 o PDFium teve várias
falhas de memória exploráveis por arquivo malicioso
([CVE-2026-10002](https://nvd.nist.gov/vuln/detail/CVE-2026-10002),
[CVE-2026-9958](https://nvd.nist.gov/vuln/detail/CVE-2026-9958)). No Chrome ele roda
numa caixa isolada; aqui rodaria ao lado das imagens dos outros usuários. Então:

- **Processo separado**, descartável, com tempo e memória limitados. Resolve
  também a proibição de threads do PDFium.
- **Atualização frequente da biblioteca**, com aviso automático. Versão fixa e
  esquecida, aqui, é vulnerabilidade.
- **Tetos conferidos antes de abrir a página.** Um PDF de 1 KB declarou uma página
  que, a 200 dpi, daria 1.600 MP. Sugestão: 50 MB, 100 páginas, 50 imagens, e os
  mesmos 40 MP por imagem.
- **PDF com senha ou corrompido:** o PDFium recusa os dois com erro claro; vira
  mensagem traduzida. A senha não é pedida nem trafega.

## O que decide se o documento continua valendo

- **PDF assinado digitalmente:** trocar uma imagem invalida a assinatura. A etapa
  2 tem de detectar e **recusar**, oferecendo a etapa 1. É o ponto mais sério.
- **PDF/A:** a troca pode tirar o arquivo da conformidade. O app não pode
  prometer PDF/A sem validar.
- **OCR embutido no escaneado:** a camada de texto invisível fica onde está. Se o
  modo papel endireitar a página, texto e imagem desalinham; na etapa 2 não se
  pode girar.
- **Mesma imagem em várias páginas** (logotipo, cabeçalho): processar uma vez.
  Imagem pequena, abaixo de uns 200 px de lado, fica como está.
- **Proveniência:** SHA-256 do PDF original, mais página e posição de cada imagem.
  O arquivo que sai é **derivado** e precisa dizer isso.
- **Dado pessoal:** um PDF junta dezenas de prints. Mesmo cache curto em memória
  (R16), sem guardar o PDF depois de extrair.

## Etapas

| | Etapa 1: PDF no lote | Etapa 2: PDF de volta |
|---|---|---|
| Usuário vê | solta o PDF e aparecem os prints dele, com o número da página | botão "Baixar PDF melhorado" |
| Backend | rota de extração, processo isolado, tetos, erros novos | troca de imagem, detecção de assinatura |
| Frontend | aceitar `.pdf`; o resto do lote, ZIP e prancha **já existem** | um botão e o aviso de documento derivado |
| Dependência | pypdfium2 | pikepdf |
| Tamanho | pequeno a médio | médio |
| Risco | segurança | validade do documento |

## Fora do escopo

Editar texto, juntar ou dividir PDF, preencher formulário, transcrever por OCR
(ADR 0004) e escurecer texto vetorial claro. Este último é tentador, mas mudaria
a cor de um documento digital que está íntegro.

## O que preciso de você

1. Autoriza a etapa 1? E a 2?
2. Qual PDF aparece mais no seu dia a dia: relatório com print, escaneado ou
   exportado do sistema? Se for o último, o ganho do recurso é pequeno.
3. Para qual tribunal ou sistema o arquivo vai? O limite de tamanho sai de lá.
