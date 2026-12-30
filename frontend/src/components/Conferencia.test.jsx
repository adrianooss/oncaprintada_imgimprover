/**
 * Conferência de leitura.
 *
 * O que se testa aqui não é "o OCR funciona" — isso é do backend. É que a
 * interface trata o resultado como ALERTA e nunca como transcrição: marca onde
 * está duvidoso, destaca o que é número, e diz na cara que o texto reconhecido
 * não substitui a imagem.
 */
import { describe, it, expect, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "vitest-axe";

import App from "../App.jsx";
import { ProvedorIdioma } from "../i18n/index.jsx";
import { colarImagem, mockFetch, respostaEnhance, respostaErro } from "../test/helpers.jsx";

function renderApp(idioma = "pt-BR") {
  return render(
    <ProvedorIdioma inicial={idioma}>
      <App />
    </ProvedorIdioma>
  );
}

/** Resposta do /conferir. */
function respostaConferencia({ media = 91.2, palavras = 40, suspeitas = [] } = {}) {
  return {
    ok: true,
    status: 200,
    headers: new Headers({ "Content-Type": "application/json" }),
    json: async () => ({
      limite: 70,
      confianca_media: media,
      total_palavras: palavras,
      total_suspeitas: suspeitas.length,
      suspeitas_numericas: suspeitas.filter((s) => s.numerico).length,
      suspeitas,
      texto: suspeitas.map((s) => s.texto).join(" "),
      largura: 2400,
      altura: 1200,
    }),
  };
}

function suspeita(texto, confianca, numerico, caixa = { x: 240, y: 120, largura: 300, altura: 30 }) {
  return { texto, confianca, numerico, caixa };
}

/** Processa uma imagem e clica em "Conferir leitura". */
async function conferir(user, resposta) {
  mockFetch(respostaEnhance(), resposta);
  colarImagem();
  await screen.findByRole("region", { name: /imagem original/i });
  await user.click(screen.getByRole("button", { name: /melhorar/i }));
  await screen.findByAltText(/após processamento/i);
  await user.click(screen.getByRole("button", { name: /conferir leitura/i }));
  return screen.findByRole("heading", { name: /conferência de leitura/i });
}

beforeEach(() => {
  mockFetch();
});

// ---------------------------------------------------------------------------
describe("acesso à conferência", () => {
  it("o botão só aparece depois de haver resultado", async () => {
    const user = userEvent.setup();
    renderApp();
    expect(screen.queryByRole("button", { name: /conferir leitura/i })).not.toBeInTheDocument();

    colarImagem();
    await screen.findByRole("region", { name: /imagem original/i });
    expect(screen.queryByRole("button", { name: /conferir leitura/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /melhorar/i }));
    expect(
      await screen.findByRole("button", { name: /conferir leitura/i })
    ).toBeInTheDocument();
  });

  it("usa o cache do servidor em vez de reenviar a imagem", async () => {
    // Conferir é ação deliberada; não pode custar outro upload.
    const fetchMock = mockFetch(respostaEnhance(), respostaConferencia());
    const user = userEvent.setup();
    renderApp();
    colarImagem();
    await screen.findByRole("region", { name: /imagem original/i });
    await user.click(screen.getByRole("button", { name: /melhorar/i }));
    await screen.findByAltText(/após processamento/i);
    await user.click(screen.getByRole("button", { name: /conferir leitura/i }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    const [url, opcoes] = fetchMock.mock.calls[1];
    expect(url).toContain("/conferir?");
    expect(url).toContain("file_hash=abcdef0123456789");
    expect(opcoes.method).toBe("POST");
    expect(opcoes.body).toBeUndefined();
  });

  it("fecha e some da tela", async () => {
    const user = userEvent.setup();
    renderApp();
    await conferir(user, respostaConferencia());

    await user.click(screen.getByRole("button", { name: /fechar conferência/i }));
    await waitFor(() =>
      expect(
        screen.queryByRole("heading", { name: /conferência de leitura/i })
      ).not.toBeInTheDocument()
    );
  });
});

// ---------------------------------------------------------------------------
describe("resultado limpo", () => {
  it("relata o que foi medido, sem afirmar que a imagem está correta", async () => {
    /**
     * "Tudo legível" seria afirmação sobre a IMAGEM; o que foi medido é a
     * hesitação do reconhecimento. Num teste real, o OCR leu "2.1.1.01" como
     * "211.01" com confiança alta e nenhum alerta disparou — alerta por
     * confiança pega o que hesitou, não o que errou.
     */
    const user = userEvent.setup();
    renderApp();
    await conferir(user, respostaConferencia({ media: 94.7, palavras: 52 }));

    const resumo = document.querySelector(".conferencia-resumo");
    expect(resumo).toHaveTextContent(/nenhum trecho duvidoso/i);
    expect(resumo).not.toHaveTextContent(/tudo legível|tudo certo|sem erros/i);
    expect(resumo).toHaveTextContent(/94\.7%/);
    expect(document.querySelectorAll(".marca")).toHaveLength(0);
  });

  it("avisa que confiança alta não garante leitura correta", async () => {
    const user = userEvent.setup();
    renderApp();
    await conferir(user, respostaConferencia({ media: 96.1, palavras: 60 }));

    expect(document.querySelector(".conferencia-nota"))
      .toHaveTextContent(/não é garantia de leitura correta|pode errar sem hesitar/i);
  });
});

// ---------------------------------------------------------------------------
describe("trechos duvidosos", () => {
  const duvidosos = [
    suspeita("905.220,17", 41.2, true, { x: 1200, y: 300, largura: 240, altura: 36 }),
    suspeita("DESPESAS", 58.0, false),
  ];

  it("resume quantos trechos ficaram duvidosos", async () => {
    const user = userEvent.setup();
    renderApp();
    await conferir(user, respostaConferencia({ media: 68.4, suspeitas: duvidosos }));

    expect(document.querySelector(".conferencia-resumo")).toHaveTextContent(/2 trechos com leitura duvidosa/i);
  });

  it("alerta separadamente quando o duvidoso é um valor", async () => {
    // Num documento contábil, número mal lido custa mais que cabeçalho mal lido.
    const user = userEvent.setup();
    renderApp();
    await conferir(user, respostaConferencia({ suspeitas: duvidosos }));

    // Uma suspeita numérica: o texto vai no singular ("Ele é um valor…").
    expect(screen.getByRole("alert")).toHaveTextContent(
      /é um valor numérico — confira antes de usar/i
    );
  });

  it("marca cada trecho na imagem, em coordenadas proporcionais", async () => {
    const user = userEvent.setup();
    renderApp();
    await conferir(user, respostaConferencia({ suspeitas: duvidosos }));

    const marcas = document.querySelectorAll(".marca");
    expect(marcas).toHaveLength(2);
    // 1200/2400 = 50%, 300/1200 = 25%, 240/2400 = 10%, 36/1200 = 3%
    expect(marcas[0].style.left).toBe("50%");
    expect(marcas[0].style.top).toBe("25%");
    expect(marcas[0].style.width).toBe("10%");
    expect(marcas[0].style.height).toBe("3%");
  });

  it("distingue visualmente a marca de um número", async () => {
    const user = userEvent.setup();
    renderApp();
    await conferir(user, respostaConferencia({ suspeitas: duvidosos }));

    const marcas = [...document.querySelectorAll(".marca")];
    expect(marcas[0]).toHaveClass("marca-numero");
    expect(marcas[1]).not.toHaveClass("marca-numero");
  });

  it("lista cada trecho com sua confiança", async () => {
    const user = userEvent.setup();
    renderApp();
    await conferir(user, respostaConferencia({ suspeitas: duvidosos }));

    const lista = document.querySelector(".conferencia-lista");
    expect(within(lista).getByText("905.220,17")).toBeInTheDocument();
    expect(within(lista).getByText("41%")).toBeInTheDocument();
    expect(within(lista).getByText("DESPESAS")).toBeInTheDocument();
  });

  it("a imagem marcada descreve o que está sendo mostrado", async () => {
    const user = userEvent.setup();
    renderApp();
    await conferir(user, respostaConferencia({ suspeitas: duvidosos }));

    expect(
      screen.getByAltText(/trechos de leitura duvidosa marcados/i)
    ).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
describe("a conferência não se apresenta como transcrição", () => {
  it("avisa que o texto reconhecido não substitui a imagem", async () => {
    // É o núcleo do R1 aplicado ao OCR: transcrição sem fé pública disfarçada
    // de imagem original seria pior que não conferir.
    const user = userEvent.setup();
    renderApp();
    await conferir(user, respostaConferencia({ suspeitas: [suspeita("12,00", 30, true)] }));

    const nota = document.querySelector(".conferencia-nota");
    expect(nota).toHaveTextContent(/não substitui a imagem/i);
    expect(nota).toHaveTextContent(/refaça a captura na origem/i);
  });

  it("não oferece copiar nem baixar o texto reconhecido", async () => {
    const user = userEvent.setup();
    renderApp();
    const secao = (await conferir(user, respostaConferencia({ suspeitas: duvidososGlobais })))
      .closest(".conferencia");

    const botoes = within(secao).getAllByRole("button").map((b) => b.textContent.toLowerCase());
    expect(botoes.join(" ")).not.toMatch(/copiar|baixar|exportar|copy|download/);
  });
});

const duvidososGlobais = [suspeita("1.234,56", 44, true)];

// ---------------------------------------------------------------------------
describe("servidor sem OCR", () => {
  it("explica que este servidor não tem a conferência instalada", async () => {
    const user = userEvent.setup();
    renderApp();
    mockFetch(
      respostaEnhance(),
      respostaErro(503, "ocr_indisponivel", "Conferência indisponível.")
    );
    colarImagem();
    await screen.findByRole("region", { name: /imagem original/i });
    await user.click(screen.getByRole("button", { name: /melhorar/i }));
    await screen.findByAltText(/após processamento/i);
    await user.click(screen.getByRole("button", { name: /conferir leitura/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /não tem a conferência de leitura instalada/i
    );
  });

  it("a mensagem acompanha o idioma da interface", async () => {
    const user = userEvent.setup();
    renderApp("es");
    mockFetch(
      respostaEnhance(),
      respostaErro(503, "ocr_indisponivel", "Conferência indisponível.")
    );
    colarImagem();
    await screen.findByRole("region", { name: /imagen original/i });
    await user.click(screen.getByRole("button", { name: /mejorar/i }));
    await screen.findByAltText(/tras el procesamiento/i);
    await user.click(screen.getByRole("button", { name: /comprobar legibilidad/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /no tiene instalada la comprobación de lectura/i
    );
  });
});

// ---------------------------------------------------------------------------
describe("acessibilidade da conferência", () => {
  it("sem violações do axe", async () => {
    const user = userEvent.setup();
    const { container } = renderApp();
    await conferir(user, respostaConferencia({ suspeitas: duvidososGlobais }));
    expect(await axe(container)).toHaveNoViolations();
  });

  it("anuncia enquanto lê", async () => {
    const user = userEvent.setup();
    renderApp();
    let liberar;
    const pendente = new Promise((r) => { liberar = r; });
    mockFetch(respostaEnhance(), pendente);

    colarImagem();
    await screen.findByRole("region", { name: /imagem original/i });
    await user.click(screen.getByRole("button", { name: /melhorar/i }));
    await screen.findByAltText(/após processamento/i);
    await user.click(screen.getByRole("button", { name: /conferir leitura/i }));

    expect(await screen.findByText(/lendo o resultado/i)).toBeInTheDocument();
    liberar(respostaConferencia());
  });

  it("as marcas são decorativas — o conteúdo está na lista", async () => {
    const user = userEvent.setup();
    renderApp();
    await conferir(user, respostaConferencia({ suspeitas: duvidososGlobais }));

    expect(document.querySelector(".conferencia-marcas")).toHaveAttribute("aria-hidden", "true");
    expect(document.querySelector(".conferencia-lista")).toBeInTheDocument();
  });
});
