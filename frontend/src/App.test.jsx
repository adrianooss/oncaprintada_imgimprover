/**
 * Bateria do frontend do Onça Printada.
 *
 * Cada bloco marcado com "regressão" corresponde a um defeito que existiu de
 * verdade e foi corrigido. Se voltar a falhar, o defeito voltou.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "vitest-axe";

import App from "./App.jsx";
import { ProvedorIdioma } from "./i18n/index.jsx";
import { objectUrls } from "./test/setup.js";
import {
  arquivoPng,
  colarImagem,
  mockFetch,
  respostaEnhance,
  respostaErro,
} from "./test/helpers.jsx";

/** A app vive dentro do provedor de idioma; os testes rodam em pt-BR. */
function renderApp(idioma = "pt-BR") {
  return render(
    <ProvedorIdioma inicial={idioma}>
      <App />
    </ProvedorIdioma>
  );
}

/** Carrega pelo input de arquivo — ao contrário do Ctrl+V, preserva o nome. */
function selecionarArquivo(arquivo) {
  const input = document.querySelector('input[type="file"]');
  fireEvent.change(input, { target: { files: [arquivo] } });
  return arquivo;
}

const botaoMelhorar = () => screen.getByRole("button", { name: /melhorar|re-processar/i });

/** Cola uma imagem e processa, esperando o resultado aparecer. */
async function processar(user, nome = "print.png") {
  colarImagem(nome);
  await screen.findByRole("region", { name: /imagem original/i });
  await user.click(botaoMelhorar());
  await screen.findByAltText(/após processamento/i);
}

beforeEach(() => {
  mockFetch();
});

// ---------------------------------------------------------------------------
describe("fluxo principal", () => {
  it("cola um print, processa e mostra original e melhorado lado a lado", async () => {
    const user = userEvent.setup();
    renderApp();

    expect(screen.getByRole("button", { name: /área de upload/i })).toBeInTheDocument();

    await processar(user);

    expect(screen.getByAltText(/imagem original/i)).toBeInTheDocument();
    expect(screen.getByAltText(/após processamento/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^download$/i })).toBeInTheDocument();
  });

  it("nomeia o arquivo colado com timestamp e extensão", async () => {
    renderApp();
    colarImagem();
    const status = await screen.findByText(/carregada\. Pressione Enter/i);
    expect(status.textContent).toMatch(/screenshot_\d{4}-\d{2}-\d{2}T[\d-]+\.png/);
  });

  it("recusa arquivo que não é imagem", async () => {
    renderApp();
    // fireEvent em vez de user.upload: o userEvent respeita accept="image/*"
    // e descartaria o arquivo antes de o app ver.
    selecionarArquivo(new File(["texto"], "nota.txt", { type: "text/plain" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/arquivo inválido/i);
  });

  it("mostra a mensagem do servidor quando o processamento falha", async () => {
    mockFetch(respostaErro(413, "imagem_grande_demais", "Imagem grande demais.", { limite_mp: 40 }));
    const user = userEvent.setup();
    renderApp();
    colarImagem();
    await screen.findByRole("region", { name: /imagem original/i });
    await user.click(botaoMelhorar());
    expect(await screen.findByRole("alert")).toHaveTextContent(/acima de 40 MP/i);
  });
});

// ---------------------------------------------------------------------------
describe("regressão: vazamento de Object URL", () => {
  it("não deixa handles órfãos ao trocar de imagem sem processar", async () => {
    renderApp();
    for (let i = 0; i < 5; i++) {
      colarImagem(`print-${i}.png`);
      await screen.findByAltText(/imagem original/i);
    }
    // Só a imagem atual continua viva; as quatro anteriores foram revogadas.
    expect(objectUrls.vivas).toHaveLength(1);
  });

  it("segura no máximo o teto do histórico e revoga o que sai", async () => {
    const user = userEvent.setup();
    renderApp();

    for (let i = 0; i < 23; i++) {
      await processar(user, `print-${i}.png`);
    }

    // Teto de 20 entradas × 2 URLs + preview e melhorado atuais = 42.
    expect(objectUrls.vivas.length).toBeLessThanOrEqual(42);
    expect(objectUrls.revogadas.length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: /histórico da sessão \(20\)/i }))
      .toBeInTheDocument();
  }, 30000);

  it("nunca revoga uma URL que ainda está sendo exibida", async () => {
    const user = userEvent.setup();
    renderApp();
    await processar(user);

    const exibidas = [...document.querySelectorAll("img")]
      .map((i) => i.getAttribute("src"))
      .filter((s) => s?.startsWith("blob:"));

    expect(exibidas.length).toBeGreaterThan(0);
    exibidas.forEach((url) => expect(objectUrls.revogadas).not.toContain(url));
  });

  it("limpar o histórico revoga tudo dele e nada da tela", async () => {
    const user = userEvent.setup();
    renderApp();
    await processar(user);

    const naTelaAntes = [...document.querySelectorAll(".compare img")]
      .map((i) => i.getAttribute("src"));

    const secaoHistorico = document.querySelector(".history-section");
    await user.click(within(secaoHistorico).getByRole("button", { name: /^limpar$/i }));

    await waitFor(() =>
      expect(screen.queryByRole("heading", { name: /histórico/i })).not.toBeInTheDocument()
    );
    naTelaAntes.forEach((url) => expect(objectUrls.revogadas).not.toContain(url));
  });
});

// ---------------------------------------------------------------------------
describe("regressão: crypto.randomUUID fora de contexto seguro", () => {
  it("continua registrando no histórico quando randomUUID não existe", async () => {
    const cryptoOriginal = globalThis.crypto;
    // http num IP de rede local: contexto inseguro, randomUUID indisponível.
    vi.stubGlobal("crypto", { ...cryptoOriginal, randomUUID: undefined });

    const user = userEvent.setup();
    renderApp();
    await processar(user);

    expect(screen.getByRole("heading", { name: /histórico da sessão \(1\)/i }))
      .toBeInTheDocument();
  });

  it("gera ids distintos no fallback", async () => {
    vi.stubGlobal("crypto", { randomUUID: undefined });
    const user = userEvent.setup();
    renderApp();
    await processar(user, "a.png");
    await processar(user, "b.png");

    const cartoes = screen.getAllByRole("button", { name: /^restaurar/i });
    expect(cartoes).toHaveLength(2);
  });
});

// ---------------------------------------------------------------------------
describe("histórico", () => {
  it("restaura a escolha do usuário, não o que o auto resolveu", async () => {
    // Usuário pediu auto/auto; o servidor resolveu color/heavy.
    mockFetch(respostaEnhance({ mode: "color", strength: "heavy" }));
    const user = userEvent.setup();
    renderApp();
    await processar(user);

    // Mexe nos seletores e depois restaura.
    await user.selectOptions(screen.getByLabelText("Modo"), "bw");
    await user.click(screen.getByRole("button", { name: /^restaurar/i }));

    await waitFor(() => {
      expect(screen.getByLabelText("Modo")).toHaveValue("auto");
      expect(screen.getByLabelText("Intensidade")).toHaveValue("auto");
    });
  });

  it("o cartão do histórico descreve o resultado para leitor de tela", async () => {
    mockFetch(respostaEnhance({ mode: "bw", strength: "light", score: "0.42" }));
    const user = userEvent.setup();
    renderApp();
    selecionarArquivo(arquivoPng("balancete.png"));
    await screen.findByRole("region", { name: /imagem original/i });
    await user.click(botaoMelhorar());
    await screen.findByAltText(/após processamento/i);

    const cartao = screen.getByRole("button", { name: /^restaurar/i });
    expect(cartao).toHaveAccessibleName(/balancete\.png/);
    expect(cartao).toHaveAccessibleName(/P&B \/ Leve/);
    expect(cartao).toHaveAccessibleName(/qualidade 42%/);
  });
});

// ---------------------------------------------------------------------------
describe("configurações", () => {
  it("avisa para re-processar quando o modo muda com intensidade em auto", async () => {
    // Regressão: a comparação era contra o modo RESOLVIDO, então trocar o modo
    // com a intensidade em "auto" não acendia o aviso.
    const user = userEvent.setup();
    renderApp();
    await processar(user);

    expect(botaoMelhorar()).toHaveTextContent("Melhorar");
    await user.selectOptions(screen.getByLabelText("Modo"), "text");

    expect(await screen.findByText(/configurações alteradas/i)).toBeInTheDocument();
    expect(botaoMelhorar()).toHaveTextContent("Re-processar");
  });

  it("esconde a intensidade no modo scan", async () => {
    const user = userEvent.setup();
    renderApp();
    expect(screen.getByLabelText("Intensidade")).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Modo"), "scan");
    expect(screen.queryByLabelText("Intensidade")).not.toBeInTheDocument();
  });

  it("reaproveita o cache do servidor no segundo processamento", async () => {
    const fetchMock = mockFetch();
    const user = userEvent.setup();
    renderApp();
    await processar(user);
    await user.click(botaoMelhorar());
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));

    expect(fetchMock.mock.calls[0][0]).toContain("/enhance?");
    expect(fetchMock.mock.calls[1][0]).toContain("/enhance-cached?");
    expect(fetchMock.mock.calls[1][0]).toContain("file_hash=abcdef0123456789");
  });

  it("reenvia o arquivo quando o cache expirou", async () => {
    const fetchMock = mockFetch(
      respostaEnhance(),
      { ok: false, status: 404, headers: new Headers() },
      respostaEnhance()
    );
    const user = userEvent.setup();
    renderApp();
    await processar(user);
    await user.click(botaoMelhorar());

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    expect(fetchMock.mock.calls[2][0]).toContain("/enhance?");
  });
});

// ---------------------------------------------------------------------------
describe("regressão: aviso de qualidade percent-encoded", () => {
  it("mostra o aviso com acento, não a forma escapada", async () => {
    mockFetch(
      respostaEnhance({
        warning: "Imagem muito pequena (120×90). Ampliação limitada para evitar distorção.",
      })
    );
    const user = userEvent.setup();
    renderApp();
    await processar(user);

    const aviso = await screen.findByText(/Ampliação limitada/);
    expect(aviso).toBeInTheDocument();
    expect(aviso.textContent).not.toContain("%C3");
  });
});

// ---------------------------------------------------------------------------
describe("lightbox", () => {
  it("abre com foco no fechar e devolve o foco ao painel no Esc", async () => {
    const user = userEvent.setup();
    renderApp();
    await processar(user);

    const gatilho = screen.getByRole("button", { name: /ampliar imagem melhorada/i });
    await user.click(gatilho);

    const dialogo = await screen.findByRole("dialog");
    expect(dialogo).toHaveAttribute("aria-modal", "true");
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /fechar visualização/i })).toHaveFocus()
    );

    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(gatilho).toHaveFocus();
  });

  it("prende o Tab dentro do diálogo", async () => {
    const user = userEvent.setup();
    renderApp();
    await processar(user);
    await user.click(screen.getByRole("button", { name: /ampliar imagem melhorada/i }));

    const dialogo = await screen.findByRole("dialog");
    const botoes = within(dialogo).getAllByRole("button");

    for (let i = 0; i < botoes.length + 2; i++) {
      await user.tab();
      expect(dialogo).toContainElement(document.activeElement);
    }
  });

  it("os controles de zoom alteram o nível mostrado", async () => {
    const user = userEvent.setup();
    renderApp();
    await processar(user);
    await user.click(screen.getByRole("button", { name: /ampliar imagem melhorada/i }));

    await screen.findByRole("dialog");
    expect(screen.getByText("100%")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /aumentar zoom/i }));
    expect(screen.getByText("150%")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /ajustar na tela/i }));
    expect(screen.getByText("100%")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
describe("acessibilidade", () => {
  it("tela inicial sem violações do axe", async () => {
    const { container } = renderApp();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("tela com resultado e histórico sem violações do axe", async () => {
    const user = userEvent.setup();
    const { container } = renderApp();
    await processar(user);
    expect(await axe(container)).toHaveNoViolations();
  });

  it("regressão: nenhum heading dentro de botão", async () => {
    const user = userEvent.setup();
    renderApp();
    await processar(user);
    expect(document.querySelector("button h1, button h2, button h3")).toBeNull();
  });

  it("regressão: nenhum controle interativo dentro de outro controle", async () => {
    renderApp();
    const aninhados = [...document.querySelectorAll('button, [role="button"]')].filter(
      (el) => el.querySelector('button, input, select, a[href], textarea')
    );
    expect(aninhados).toEqual([]);
  });

  it("a barra de progresso é indeterminada, sem valores fantasma", async () => {
    mockFetch(new Promise(() => {})); // pendura o fetch para a barra ficar visível
    const user = userEvent.setup();
    renderApp();
    colarImagem();
    await screen.findByRole("region", { name: /imagem original/i });
    await user.click(botaoMelhorar());

    const barra = await screen.findByRole("progressbar");
    expect(barra).not.toHaveAttribute("aria-valuemin");
    expect(barra).not.toHaveAttribute("aria-valuenow");
  });

  it("a hierarquia de headings começa em h1 e não pula nível", async () => {
    const user = userEvent.setup();
    renderApp();
    await processar(user);

    const niveis = screen
      .getAllByRole("heading")
      .map((h) => Number(h.tagName[1]));
    expect(niveis[0]).toBe(1);
    niveis.slice(1).forEach((n, i) => expect(n - niveis[i]).toBeLessThanOrEqual(1));
  });

  it("anuncia o resultado numa região aria-live", async () => {
    const user = userEvent.setup();
    renderApp();
    await processar(user);

    const live = document.querySelector('[aria-live="polite"]');
    expect(live).toHaveTextContent(/melhorada com sucesso/i);
  });
});

// ---------------------------------------------------------------------------
describe("download", () => {
  it("não duplica a extensão no nome do arquivo", async () => {
    const user = userEvent.setup();
    renderApp();
    selecionarArquivo(arquivoPng("balancete.png"));
    await screen.findByRole("region", { name: /imagem original/i });
    await user.click(botaoMelhorar());
    await screen.findByAltText(/após processamento/i);

    const clique = vi.spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(function () {
        expect(this.download).toBe("oncaprintada_balancete.png");
      });

    await user.click(screen.getByRole("button", { name: /^download$/i }));
    expect(clique).toHaveBeenCalledOnce();
  });
});
