/** Copiar para a área de transferência: o caminho mais curto até o Word. */
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { arquivoPng, mockFetch } from "./test/helpers.jsx";

let escrever;

beforeEach(() => {
  // PODE_COPIAR é decidido na carga do módulo: precisa existir antes do import.
  vi.resetModules();
  escrever = vi.fn().mockResolvedValue();
  vi.stubGlobal("ClipboardItem", class { constructor(d) { this.d = d; } });
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { write: escrever } });
});
afterEach(() => { delete navigator.clipboard; });

async function abrirComResultado() {
  mockFetch();
  const { default: App } = await import("./App.jsx");
  const { ProvedorIdioma } = await import("./i18n/index.jsx");
  render(<ProvedorIdioma inicial="pt-BR"><App /></ProvedorIdioma>);
  fireEvent.change(document.querySelector('input[type="file"]'), { target: { files: [arquivoPng()] } });
  fireEvent.click(screen.getByRole("button", { name: "Melhorar" }));
  return screen.findByRole("button", { name: "Copiar" });
}

it("copia o PNG melhorado e confirma no próprio botão", async () => {
  fireEvent.click(await abrirComResultado());
  await screen.findByRole("button", { name: "Copiado" });
  const blob = escrever.mock.calls[0][0][0].d["image/png"];
  expect(blob).toBeInstanceOf(Blob);
  expect(blob.type).toBe("image/png");
});

it("quando o navegador recusa, diz o que fazer", async () => {
  escrever.mockRejectedValue(new Error("NotAllowedError"));
  fireEvent.click(await abrirComResultado());
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/use o download/i));
});

it("copiar de novo com sucesso tira o aviso da recusa anterior", async () => {
  escrever.mockRejectedValueOnce(new Error("NotAllowedError"));
  const botao = await abrirComResultado();
  fireEvent.click(botao);
  await screen.findByRole("alert");
  fireEvent.click(botao);
  await screen.findByRole("button", { name: "Copiado" });
  expect(screen.queryByRole("alert")).toBeNull();
});
