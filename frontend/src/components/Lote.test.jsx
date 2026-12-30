/**
 * Processamento em lote.
 *
 * O caso de uso real não é uma imagem: é fechar um relatório com 10 a 30
 * prints. Estes testes cobrem a fila, o pacote e o que acontece quando uma
 * das imagens falha no meio do caminho.
 */
import { describe, it, expect, beforeEach, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "vitest-axe";

import App from "../App.jsx";
import { ProvedorIdioma } from "../i18n/index.jsx";
import { montarZip } from "../lib/zip.js";
import { arquivoPng, mockFetch, respostaEnhance, respostaErro } from "../test/helpers.jsx";

function renderApp() {
  return render(
    <ProvedorIdioma inicial="pt-BR">
      <App />
    </ProvedorIdioma>
  );
}

function soltarArquivos(arquivos) {
  const input = document.querySelector('input[type="file"]');
  fireEvent.change(input, { target: { files: arquivos } });
}

const lote = (n) =>
  Array.from({ length: n }, (_, i) => arquivoPng(`print-${i + 1}.png`));

beforeEach(() => {
  mockFetch();
});

// ---------------------------------------------------------------------------
describe("entrada de vários arquivos", () => {
  it("um arquivo continua no caminho de imagem única", async () => {
    renderApp();
    soltarArquivos([arquivoPng("unico.png")]);
    expect(await screen.findByRole("region", { name: /imagem original/i })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /lote/i })).not.toBeInTheDocument();
  });

  it("vários arquivos abrem a fila de lote", async () => {
    renderApp();
    soltarArquivos(lote(4));
    expect(await screen.findByRole("heading", { name: /lote — 4 imagens/i })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: /imagem original/i })).not.toBeInTheDocument();
  });

  it("descarta o que não é imagem e mantém o resto", async () => {
    renderApp();
    soltarArquivos([
      arquivoPng("a.png"),
      new File(["x"], "nota.txt", { type: "text/plain" }),
      arquivoPng("b.png"),
    ]);
    expect(await screen.findByRole("heading", { name: /lote — 2 imagens/i })).toBeInTheDocument();
  });

  it("avisa quando passa do teto de 50", async () => {
    renderApp();
    soltarArquivos(lote(53));
    expect(await screen.findByRole("heading", { name: /lote — 50 imagens/i })).toBeInTheDocument();
    const live = document.querySelector('[aria-live="polite"]');
    await waitFor(() => expect(live).toHaveTextContent(/limite de 50/i));
  });
});

// ---------------------------------------------------------------------------
describe("processamento da fila", () => {
  it("processa em série e marca cada item como pronto", async () => {
    const fetchMock = mockFetch();
    const user = userEvent.setup();
    renderApp();
    soltarArquivos(lote(3));

    await user.click(await screen.findByRole("button", { name: /processar tudo/i }));

    await waitFor(() =>
      expect(screen.getAllByText(/^pronto/)).toHaveLength(3), { timeout: 5000 }
    );
    expect(fetchMock).toHaveBeenCalledTimes(3);
    // Fila em série: cada item envia o arquivo, nenhum reaproveita hash alheio.
    fetchMock.mock.calls.forEach(([url]) => expect(url).toContain("/enhance?"));
  });

  it("uma falha não derruba as outras", async () => {
    mockFetch(
      respostaEnhance(),
      respostaErro(413, "imagem_grande_demais", "Imagem grande demais.", { limite_mp: 40 }),
      respostaEnhance()
    );
    const user = userEvent.setup();
    renderApp();
    soltarArquivos(lote(3));

    await user.click(await screen.findByRole("button", { name: /processar tudo/i }));

    await waitFor(() => expect(screen.getAllByText(/^pronto/)).toHaveLength(2), { timeout: 5000 });
    expect(screen.getByText(/^falhou/)).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(/acima de 40 MP/i);
  });

  it("a barra de progresso do lote é determinada e anuncia a contagem", async () => {
    const user = userEvent.setup();
    renderApp();
    soltarArquivos(lote(2));

    const barra = await screen.findByRole("progressbar", { name: /progresso do lote/i });
    expect(barra).toHaveAttribute("aria-valuenow", "0");

    await user.click(screen.getByRole("button", { name: /processar tudo/i }));
    await waitFor(() => expect(barra).toHaveAttribute("aria-valuenow", "100"), { timeout: 5000 });
    expect(barra).toHaveAttribute("aria-valuetext", "2 de 2 concluídas");
  });

  it("sair do lote limpa a fila e devolve a zona de upload", async () => {
    const user = userEvent.setup();
    renderApp();
    soltarArquivos(lote(3));

    const cabecalho = (await screen.findByRole("heading", { name: /lote/i })).closest(".lote-header");
    await user.click(within(cabecalho).getByRole("button", { name: /^limpar$/i }));

    await waitFor(() =>
      expect(screen.getByRole("button", { name: /área de upload/i })).toBeInTheDocument()
    );
  });
});

// ---------------------------------------------------------------------------
describe("download", () => {
  it("cada item pronto tem seu próprio download, sem extensão dupla", async () => {
    const user = userEvent.setup();
    renderApp();
    soltarArquivos([arquivoPng("balancete.png"), arquivoPng("empenho.png")]);
    await user.click(await screen.findByRole("button", { name: /processar tudo/i }));
    await waitFor(() => expect(screen.getAllByText(/^pronto/)).toHaveLength(2), { timeout: 5000 });

    const nomes = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function () {
      nomes.push(this.download);
    });

    for (const b of screen.getAllByRole("button", { name: /^download$/i })) {
      await user.click(b);
    }
    expect(nomes).toEqual(["oncaprintada_balancete.png", "oncaprintada_empenho.png"]);
  });

  it("o botão de zip só aparece quando há resultado", async () => {
    const user = userEvent.setup();
    renderApp();
    soltarArquivos(lote(2));
    expect(screen.queryByRole("button", { name: /\.zip/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /processar tudo/i }));
    expect(
      await screen.findByRole("button", { name: /baixar 2 em \.zip/i }, { timeout: 5000 })
    ).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
describe("gerador de zip", () => {
  const bytes = (s) => new TextEncoder().encode(s);

  it("produz a assinatura de zip e o registro final", async () => {
    const zip = await montarZip([{ nome: "a.txt", dados: bytes("alpha") }]);
    const b = new Uint8Array(await zip.arrayBuffer());
    expect(Array.from(b.slice(0, 4))).toEqual([0x50, 0x4b, 0x03, 0x04]);
    // Fim do diretório central, nos últimos 22 bytes.
    expect(Array.from(b.slice(-22, -18))).toEqual([0x50, 0x4b, 0x05, 0x06]);
    expect(zip.type).toBe("application/zip");
  });

  it("registra a quantidade certa de entradas", async () => {
    const zip = await montarZip(
      ["a", "b", "c"].map((n) => ({ nome: `${n}.png`, dados: bytes(n) }))
    );
    const dv = new DataView(await zip.arrayBuffer());
    expect(dv.getUint16(dv.byteLength - 22 + 10, true)).toBe(3);
  });

  it("desambigua nomes repetidos preservando a extensão", async () => {
    const zip = await montarZip([
      { nome: "print.png", dados: bytes("1") },
      { nome: "print.png", dados: bytes("2") },
      { nome: "print.png", dados: bytes("3") },
    ]);
    const texto = new TextDecoder().decode(await zip.arrayBuffer());
    expect(texto).toContain("print.png");
    expect(texto).toContain("print (2).png");
    expect(texto).toContain("print (3).png");
  });

  it("guarda o conteúdo sem comprimir — PNG já é deflate por dentro", async () => {
    const conteudo = bytes("conteudo previsivel");
    const zip = await montarZip([{ nome: "x.bin", dados: conteudo }]);
    const dv = new DataView(await zip.arrayBuffer());
    expect(dv.getUint16(8, true)).toBe(0); // método 0 = store
    expect(dv.getUint32(18, true)).toBe(conteudo.length); // tamanho comprimido
    expect(dv.getUint32(22, true)).toBe(conteudo.length); // tamanho original
  });

  it("marca os nomes como UTF-8", async () => {
    // Balancete de município com acento no nome é o caso normal, não a exceção.
    const zip = await montarZip([{ nome: "balancete_março.png", dados: bytes("x") }]);
    const dv = new DataView(await zip.arrayBuffer());
    expect(dv.getUint16(6, true) & 0x0800).toBe(0x0800);
  });
});

// ---------------------------------------------------------------------------
describe("acessibilidade do lote", () => {
  it("a fila não tem violações do axe", async () => {
    const user = userEvent.setup();
    const { container } = renderApp();
    soltarArquivos(lote(3));
    await user.click(await screen.findByRole("button", { name: /processar tudo/i }));
    await waitFor(() => expect(screen.getAllByText(/^pronto/)).toHaveLength(3), { timeout: 5000 });

    expect(await axe(container)).toHaveNoViolations();
  });

  it("cada miniatura descreve qual arquivo ela amplia", async () => {
    const user = userEvent.setup();
    renderApp();
    // um arquivo só não entra em lote; dois mantêm a fila
    soltarArquivos([arquivoPng("balancete.png"), arquivoPng("empenho.png")]);
    await user.click(await screen.findByRole("button", { name: /processar tudo/i }));

    expect(
      await screen.findByRole("button", { name: /ampliar resultado de balancete\.png/i })
    ).toBeInTheDocument();
  });
});
