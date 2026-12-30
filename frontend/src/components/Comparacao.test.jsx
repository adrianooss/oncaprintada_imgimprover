/**
 * Comparação sobreposta e movimento reduzido.
 *
 * Lado a lado serve para ver o enquadramento; para julgar NITIDEZ — que é o
 * produto — os dois precisam cair no mesmo ponto da retina. Por isso o modo
 * sobreposto existe, e por isso ele precisa funcionar no teclado também.
 */
import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "vitest-axe";

import App from "../App.jsx";
import { ProvedorIdioma } from "../i18n/index.jsx";
import { colarImagem, mockFetch } from "../test/helpers.jsx";

function renderApp() {
  return render(
    <ProvedorIdioma inicial="pt-BR">
      <App />
    </ProvedorIdioma>
  );
}

async function processar(user) {
  colarImagem();
  await screen.findByRole("region", { name: /imagem original/i });
  await user.click(screen.getByRole("button", { name: /melhorar/i }));
  await screen.findByAltText(/após processamento/i);
}

beforeEach(() => {
  mockFetch();
});

// ---------------------------------------------------------------------------
describe("alternador de comparação", () => {
  it("só aparece depois de haver resultado", async () => {
    const user = userEvent.setup();
    renderApp();
    colarImagem();
    await screen.findByRole("region", { name: /imagem original/i });

    expect(screen.queryByRole("button", { name: /sobreposto/i })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /melhorar/i }));
    await screen.findByAltText(/após processamento/i);
    expect(screen.getByRole("button", { name: /sobreposto/i })).toBeInTheDocument();
  });

  it("anuncia qual modo está ativo com aria-pressed", async () => {
    const user = userEvent.setup();
    renderApp();
    await processar(user);

    const ladoALado = screen.getByRole("button", { name: /lado a lado/i });
    const sobreposto = screen.getByRole("button", { name: /sobreposto/i });
    expect(ladoALado).toHaveAttribute("aria-pressed", "true");
    expect(sobreposto).toHaveAttribute("aria-pressed", "false");

    await user.click(sobreposto);
    expect(sobreposto).toHaveAttribute("aria-pressed", "true");
    expect(ladoALado).toHaveAttribute("aria-pressed", "false");
  });

  it("volta para lado a lado ao carregar outra imagem", async () => {
    const user = userEvent.setup();
    renderApp();
    await processar(user);
    await user.click(screen.getByRole("button", { name: /sobreposto/i }));

    colarImagem("outro.png");
    await waitFor(() =>
      expect(screen.getByRole("region", { name: /imagem original/i })).toBeInTheDocument()
    );
  });
});

// ---------------------------------------------------------------------------
describe("divisória sobreposta", () => {
  async function abrirSobreposto(user) {
    await processar(user);
    await user.click(screen.getByRole("button", { name: /sobreposto/i }));
    return screen.getByRole("slider", { name: /divisória/i });
  }

  it("é um slider real, operável por teclado", async () => {
    const user = userEvent.setup();
    renderApp();
    const divisoria = await abrirSobreposto(user);

    expect(divisoria).toHaveValue("50");
    divisoria.focus();

    await user.keyboard("{ArrowRight}{ArrowRight}");
    expect(Number(divisoria.value)).toBeGreaterThan(50);

    await user.keyboard("{Home}");
    expect(divisoria).toHaveValue("0");

    await user.keyboard("{End}");
    expect(divisoria).toHaveValue("100");
  });

  it("Shift move em passo maior", async () => {
    const user = userEvent.setup();
    renderApp();
    const divisoria = await abrirSobreposto(user);
    divisoria.focus();

    await user.keyboard("{Shift>}{ArrowLeft}{/Shift}");
    expect(Number(divisoria.value)).toBe(40);
  });

  it("mostra as duas imagens em registro, com alt distinto", async () => {
    const user = userEvent.setup();
    renderApp();
    await abrirSobreposto(user);

    expect(screen.getByAltText(/imagem original carregada/i)).toBeInTheDocument();
    expect(screen.getByAltText(/após processamento/i)).toBeInTheDocument();
  });

  it("não tem violações do axe", async () => {
    const user = userEvent.setup();
    const { container } = renderApp();
    await abrirSobreposto(user);
    expect(await axe(container)).toHaveNoViolations();
  });
});

// ---------------------------------------------------------------------------
describe("movimento reduzido", () => {
  function fingirPreferencia(reduzir) {
    vi.stubGlobal("matchMedia", (consulta) => ({
      matches: reduzir && consulta.includes("prefers-reduced-motion"),
      media: consulta,
      addEventListener: () => {},
      removeEventListener: () => {},
    }));
  }

  it("suprime o flash de tela cheia quando o sistema pede menos movimento", async () => {
    // Efeito de alto contraste em tela cheia é gatilho vestibular e de
    // enxaqueca. WCAG 2.3.3.
    fingirPreferencia(true);
    const user = userEvent.setup();
    renderApp();
    colarImagem();
    await screen.findByRole("region", { name: /imagem original/i });

    await user.click(screen.getByRole("button", { name: /melhorar/i }));
    expect(document.querySelector(".onca-flash")).toBeNull();
    await screen.findByAltText(/após processamento/i);
    expect(document.querySelector(".onca-flash")).toBeNull();
  });

  it("cancela o timer do flash ao desmontar", async () => {
    // Sem cancelar, sair da página no meio do flash deixa um temporizador vivo
    // mexendo em componente desmontado — o Vitest pegou isso como exceção não
    // capturada depois do teardown.
    fingirPreferencia(false);
    const user = userEvent.setup();
    const { unmount } = renderApp();
    colarImagem();
    await screen.findByRole("region", { name: /imagem original/i });
    await user.click(screen.getByRole("button", { name: /melhorar/i }));

    const limpar = vi.spyOn(globalThis, "clearTimeout");
    unmount();
    expect(limpar).toHaveBeenCalled();
  });

  it("mostra o flash quando não há essa preferência", async () => {
    fingirPreferencia(false);
    const user = userEvent.setup();
    renderApp();
    colarImagem();
    await screen.findByRole("region", { name: /imagem original/i });

    await user.click(screen.getByRole("button", { name: /melhorar/i }));
    expect(document.querySelector(".onca-flash")).not.toBeNull();
  });
});

// ---------------------------------------------------------------------------
describe("nota de proveniência e privacidade", () => {
  it("aparece junto com o resultado, dizendo o que acontece com a imagem", async () => {
    const user = userEvent.setup();
    renderApp();
    expect(screen.queryByText(/30 minutos/i)).not.toBeInTheDocument();

    await processar(user);
    expect(screen.getByText(/procedência do original/i)).toBeInTheDocument();
    expect(screen.getByText(/30 minutos/i)).toBeInTheDocument();
  });
});
