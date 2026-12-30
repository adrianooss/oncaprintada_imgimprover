/**
 * Integridade: o que está na tela é mesmo daquele arquivo?
 *
 * Num app de prova, mostrar o resultado de A com o nome de B é o pior defeito
 * possível — pior que não funcionar, porque parece que funcionou. Todos os casos
 * daqui falhavam antes da revisão de dezembro/2026.
 */
import { describe, it, expect, vi } from "vitest";
import { createEvent, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import App from "./App.jsx";
import { ProvedorIdioma } from "./i18n/index.jsx";
import {
  arquivoPng, colarImagem, mockFetch, respostaEnhance, respostaErro,
} from "./test/helpers.jsx";

const renderApp = (idioma = "pt-BR") =>
  render(<ProvedorIdioma inicial={idioma}><App /></ProvedorIdioma>);

const escolher = (...arquivos) =>
  fireEvent.change(document.querySelector('input[type="file"]'), { target: { files: arquivos } });

const melhorar = () => screen.getByRole("button", { name: /^(melhorar|re-processar)$/i });

/** Promessa que o teste resolve quando quiser: é a rede lenta. */
function pendente() {
  let soltar;
  const promessa = new Promise((r) => { soltar = r; });
  return { promessa, soltar };
}

const respostaConferir = (suspeitas = []) => ({
  ok: true, status: 200, headers: new Headers(),
  json: async () => ({
    limite: 70, confianca_media: 90, total_palavras: 9, total_suspeitas: suspeitas.length,
    suspeitas_numericas: 0, suspeitas, largura: 2400, altura: 1200,
  }),
});

// ---------------------------------------------------------------------------
describe("trocar de imagem no meio do processamento", () => {
  it("o resultado de A não aparece como sendo de B", async () => {
    const lento = pendente();
    const fetchMock = vi.fn().mockReturnValueOnce(lento.promessa)
      .mockResolvedValue(respostaEnhance({ hash: "b".repeat(16) }));
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    renderApp();

    escolher(arquivoPng("A.png"));
    await user.click(melhorar());
    colarImagem();
    await act20();
    lento.soltar(respostaEnhance({ hash: "a".repeat(16) }));
    await act20();

    expect(screen.queryByAltText(/após processamento/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/histórico da sessão/i)).not.toBeInTheDocument();

    // E processar B tem de ENVIAR B, não reaproveitar o hash de A.
    await user.click(melhorar());
    await screen.findByAltText(/após processamento/i);
    expect(fetchMock.mock.calls[1][0]).toContain("/enhance?");
  });

  it("limpar durante o processamento não ressuscita o resultado", async () => {
    const lento = pendente();
    vi.stubGlobal("fetch", vi.fn().mockReturnValueOnce(lento.promessa));
    const user = userEvent.setup();
    renderApp();
    escolher(arquivoPng("A.png"));
    await user.click(melhorar());
    await user.click(screen.getByRole("button", { name: /^limpar$/i }));
    lento.soltar(respostaEnhance());
    await act20();
    expect(screen.queryByText(/histórico da sessão/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });
});

const act20 = () => waitFor(() => new Promise((r) => setTimeout(r, 20)));

// ---------------------------------------------------------------------------
describe("a conferência fala da imagem que está na tela", () => {
  async function prontaParaConferir(user, ...respostas) {
    const f = mockFetch(respostaEnhance(), ...respostas);
    renderApp();
    escolher(arquivoPng("A.png"));
    await user.click(melhorar());
    await screen.findByAltText(/após processamento/i);
    return f;
  }

  it("confere com o modo que GEROU o resultado, não com o que está no seletor", async () => {
    const user = userEvent.setup();
    const f = await prontaParaConferir(user, respostaConferir());
    await user.selectOptions(screen.getByLabelText("Modo"), "bw");
    await user.click(screen.getByRole("button", { name: /conferir leitura/i }));
    await screen.findByText(/nenhum trecho duvidoso/i);
    expect(f.mock.calls[1][0]).toContain("mode=auto");
  });

  it("não ler nada não é o mesmo que estar tudo bem", async () => {
    const user = userEvent.setup();
    await prontaParaConferir(user, {
      ...respostaConferir(),
      json: async () => ({
        limite: 70, confianca_media: 0, total_palavras: 0, total_suspeitas: 0,
        suspeitas_numericas: 0, suspeitas: [], largura: 2400, altura: 1200,
      }),
    });
    await user.click(screen.getByRole("button", { name: /conferir leitura/i }));
    expect(await screen.findByText(/não consegui ler/i)).toBeInTheDocument();
    expect(screen.queryByText(/nenhum trecho duvidoso/i)).not.toBeInTheDocument();
  });

  it("some quando entra outra imagem", async () => {
    const user = userEvent.setup();
    await prontaParaConferir(user, respostaConferir());
    await user.click(screen.getByRole("button", { name: /conferir leitura/i }));
    await screen.findByText(/nenhum trecho duvidoso/i);
    colarImagem();
    await waitFor(() =>
      expect(screen.queryByText(/nenhum trecho duvidoso/i)).not.toBeInTheDocument());
  });
});

// ---------------------------------------------------------------------------
describe("lote", () => {
  const abrirLote = async () => {
    escolher(arquivoPng("a.png"), arquivoPng("b.png"));
    return screen.findByRole("button", { name: /processar tudo/i });
  };

  it("mudar o modo permite processar de novo", async () => {
    const user = userEvent.setup();
    const f = mockFetch();
    renderApp();
    await user.click(await abrirLote());
    await waitFor(() => expect(screen.getAllByText(/^pronto/)).toHaveLength(2));
    await user.selectOptions(screen.getByLabelText("Modo"), "bw");
    await user.click(screen.getByRole("button", { name: /processar/i }));
    await waitFor(() => expect(f).toHaveBeenCalledTimes(4));
    expect(f.mock.calls[3][0]).toContain("mode=bw");
  });

  it("espera e tenta de novo quando bate no limite de taxa", async () => {
    const user = userEvent.setup();
    const f = mockFetch(
      respostaErro(429, "limite_de_taxa", "Muitas requisições.", { segundos: 0.01 }));
    renderApp();
    await user.click(await abrirLote());
    await waitFor(() => expect(screen.getAllByText(/^pronto/)).toHaveLength(2));
    expect(f).toHaveBeenCalledTimes(3);
    expect(screen.queryByText(/falhou/i)).not.toBeInTheDocument();
  });

  it("mostra o modo traduzido, não o nome interno", async () => {
    const user = userEvent.setup();
    mockFetch();
    renderApp();
    await user.click(await abrirLote());
    await waitFor(() => expect(screen.getAllByText(/^pronto/)).toHaveLength(2));
    expect(screen.getAllByText(/^pronto/)[0]).toHaveTextContent("pronto · Colorido");
  });

  it("colar uma imagem sai do lote em vez de sumir com ela", async () => {
    mockFetch();
    renderApp();
    await abrirLote();
    colarImagem();
    expect(await screen.findByRole("region", { name: /imagem original/i })).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
describe("soltar arquivo fora da área de upload", () => {
  it("não deixa o navegador abrir o arquivo e derrubar a sessão", async () => {
    mockFetch();
    renderApp();
    escolher(arquivoPng("A.png"));
    await screen.findByRole("region", { name: /imagem original/i });

    const alvo = document.body;
    const soltar = createEvent.drop(alvo, { dataTransfer: { files: [arquivoPng("B.png")] } });
    fireEvent(alvo, soltar);
    expect(soltar.defaultPrevented).toBe(true);
    await waitFor(() => expect(document.querySelector('[aria-live="polite"]'))
      .toHaveTextContent("B.png"));
  });
});

// ---------------------------------------------------------------------------
describe("idioma", () => {
  it("o aviso de qualidade segue a interface", async () => {
    mockFetch(respostaEnhance({ warning: "imagem_minuscula" }));
    const user = userEvent.setup();
    renderApp("en");
    escolher(arquivoPng("a.png"));
    await user.click(screen.getByRole("button", { name: "Enhance" }));
    const aviso = await waitFor(() => {
      const el = document.querySelector(".quality-warning");
      expect(el).not.toBeNull();
      return el;
    });
    expect(aviso).toHaveTextContent(/very small/i);
  });
});

// ---------------------------------------------------------------------------
describe("divisória da comparação", () => {
  it("arrasta em cima da imagem, como a dica promete", async () => {
    mockFetch();
    const user = userEvent.setup();
    renderApp();
    escolher(arquivoPng("a.png"));
    await user.click(melhorar());
    await user.click(await screen.findByRole("button", { name: /sobreposto/i }));
    const palco = document.querySelector(".overlay-stage");
    palco.getBoundingClientRect = () => ({ left: 0, width: 200, top: 0, height: 100 });
    palco.setPointerCapture = vi.fn();
    fireEvent.pointerDown(palco, { clientX: 40, pointerId: 1 });
    expect(within(document.body).getByRole("slider")).toHaveValue("20");
  });
});
