/**
 * Prancha A4.
 *
 * É onde o app deixa de entregar imagem e passa a entregar documento. A
 * legenda de cada folha é o que sustenta a prova; se ela sair errada ou
 * incompleta, a folha vale menos que o print original.
 */
import { describe, it, expect, beforeEach, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "vitest-axe";

import App from "../App.jsx";
import { ProvedorIdioma } from "../i18n/index.jsx";
import { arquivoPng, mockFetch, respostaEnhance } from "../test/helpers.jsx";

const SHA = "9f2c4a1b8e7d6053f1a2b3c4d5e6f70819a2b3c4d5e6f708192a3b4c5d6e7f80";

function renderApp(idioma = "pt-BR") {
  return render(
    <ProvedorIdioma inicial={idioma}>
      <App />
    </ProvedorIdioma>
  );
}

function soltarArquivos(arquivos) {
  fireEvent.change(document.querySelector('input[type="file"]'), {
    target: { files: arquivos },
  });
}

/**
 * Processa um lote e abre a prancha.
 *
 * Mínimo de duas imagens: uma só segue o caminho de imagem única e nunca
 * chega ao lote.
 */
async function abrirPrancha(user, quantos = 2, resposta) {
  quantos = Math.max(2, quantos);
  mockFetch(...(resposta ? Array(quantos).fill(resposta) : []));
  soltarArquivos(
    Array.from({ length: quantos }, (_, i) => arquivoPng(`balancete_0${i + 1}.png`))
  );
  await user.click(await screen.findByRole("button", { name: /processar tudo/i }));
  await waitFor(() => expect(screen.getAllByText(/^pronto/)).toHaveLength(quantos), {
    timeout: 6000,
  });
  await user.click(screen.getByRole("button", { name: /montar prancha a4/i }));
  return screen.findByRole("heading", { name: /prancha a4/i });
}

beforeEach(() => {
  mockFetch();
});

// ---------------------------------------------------------------------------
describe("acesso à prancha", () => {
  it("o botão só aparece quando há resultado pronto", async () => {
    const user = userEvent.setup();
    renderApp();
    soltarArquivos([arquivoPng("a.png"), arquivoPng("b.png")]);
    await screen.findByRole("heading", { name: /lote/i });

    expect(screen.queryByRole("button", { name: /montar prancha/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /processar tudo/i }));
    expect(
      await screen.findByRole("button", { name: /montar prancha a4/i }, { timeout: 6000 })
    ).toBeInTheDocument();
  });

  it("volta para o lote sem perder a fila", async () => {
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 2);

    await user.click(screen.getByRole("button", { name: /voltar ao lote/i }));
    expect(await screen.findByRole("heading", { name: /lote — 2 imagens/i })).toBeInTheDocument();
    expect(screen.getAllByText(/^pronto/)).toHaveLength(2);
  });
});

// ---------------------------------------------------------------------------
describe("legenda de procedência", () => {
  it("uma folha por resultado, numeradas", async () => {
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 3);

    expect(document.querySelectorAll(".folha")).toHaveLength(3);
    expect(screen.getByText("1 de 3")).toBeInTheDocument();
    expect(screen.getByText("3 de 3")).toBeInTheDocument();
  });

  it("traz o nome do arquivo, o tratamento e a versão do pipeline", async () => {
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(
      user, 2,
      respostaEnhance({ mode: "bw", strength: "heavy", sha256: SHA, versao: "2.0.0" })
    );

    const folha = document.querySelector(".folha");
    expect(within(folha).getByText("balancete_01.png")).toBeInTheDocument();
    expect(within(folha).getByText(/P&B \/ Forte/)).toBeInTheDocument();
    expect(within(folha).getByText("2.0.0")).toBeInTheDocument();
  });

  it("identifica o original pelo SHA-256, não pela chave de cache", async () => {
    // O X-File-Hash de 16 dígitos é chave de cache; identificar prova com ele
    // seria confundir dois conceitos diferentes.
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 2, respostaEnhance({ sha256: SHA }));

    const origem = document.querySelector(".folha-legenda .mono");
    expect(origem).toHaveTextContent(`SHA-256 ${SHA.slice(0, 12)}`);
  });

  it("diz claramente quando o servidor não informou a origem", async () => {
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 2, respostaEnhance({ sha256: null }));

    expect(screen.getAllByText(/não informado pelo servidor/i)).toHaveLength(2);
  });

  it("carrega a declaração de que nada foi sintetizado", async () => {
    // R1 escrito na folha: é o que o destinatário do documento lê.
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 2);

    const declaracao = document.querySelector(".folha-declaracao");
    expect(declaracao).toHaveTextContent(/determinística/i);
    expect(declaracao).toHaveTextContent(/nenhum conteúdo foi sintetizado/i);
  });

  it("a declaração acompanha o idioma da interface", async () => {
    const user = userEvent.setup();
    renderApp("en");
    mockFetch();
    soltarArquivos([arquivoPng("a.png"), arquivoPng("b.png")]);
    await user.click(await screen.findByRole("button", { name: /process all/i }));
    await waitFor(() => expect(screen.getAllByText(/^done/)).toHaveLength(2), { timeout: 6000 });
    await user.click(screen.getByRole("button", { name: /build a4 sheet/i }));

    expect(
      await screen.findAllByText(/no content was synthesised or generated by AI/i)
    ).toHaveLength(2);
  });
});

// ---------------------------------------------------------------------------
describe("impressão", () => {
  it("o botão dispara a impressão do navegador", async () => {
    // Sem biblioteca de PDF de propósito: ela rasterizaria a imagem de novo, e
    // recodificar uma prova é o que R1 evita.
    const imprimir = vi.fn();
    vi.stubGlobal("print", imprimir);

    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 2);
    await user.click(screen.getByRole("button", { name: /imprimir ou salvar em pdf/i }));

    expect(imprimir).toHaveBeenCalledOnce();
  });

  it("os controles são marcados para sumir na impressão", async () => {
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 2);

    expect(document.querySelector(".prancha-barra")).toHaveClass("no-imprimir");
    expect(document.querySelector(".prancha-dica")).toHaveClass("no-imprimir");
  });
});

// ---------------------------------------------------------------------------
describe("acessibilidade da prancha", () => {
  it("sem violações do axe", async () => {
    const user = userEvent.setup();
    const { container } = renderApp();
    await abrirPrancha(user, 2);
    expect(await axe(container)).toHaveNoViolations();
  });

  it("cada imagem descreve de qual arquivo veio", async () => {
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 2);
    expect(
      screen.getByAltText(/resultado processado de balancete_01\.png/i)
    ).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
describe("orientação da folha", () => {
  /**
   * Balancete de ERP é faixa larga e baixa. Em retrato ele ocuparia menos de
   * um terço da folha — papel gasto e texto menor do que precisaria ser.
   */
  it("faixa larga e baixa vira paisagem", async () => {
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 2, respostaEnhance({ width: "2400", height: "390" }));

    expect(document.querySelectorAll(".folha-paisagem")).toHaveLength(2);
    expect(document.querySelectorAll(".folha-retrato")).toHaveLength(0);
  });

  it("captura alta continua em retrato", async () => {
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 2, respostaEnhance({ width: "1200", height: "2000" }));

    expect(document.querySelectorAll(".folha-retrato")).toHaveLength(2);
  });

  it("imagem praticamente quadrada fica em retrato", async () => {
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 2, respostaEnhance({ width: "1000", height: "1000" }));

    expect(document.querySelectorAll(".folha-retrato")).toHaveLength(2);
  });

  it("cai para retrato quando o servidor não informa dimensões", async () => {
    const user = userEvent.setup();
    renderApp();
    await abrirPrancha(user, 2, respostaEnhance({ width: "", height: "" }));

    expect(document.querySelectorAll(".folha-retrato")).toHaveLength(2);
  });
});
