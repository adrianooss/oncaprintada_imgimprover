import { vi } from "vitest";
import { fireEvent } from "@testing-library/react";

/** PNG 1×1 válido — o suficiente para um File com type image/png. */
const PNG_1X1 = Uint8Array.from([
  0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0x00, 0x00, 0x00, 0x0d,
  0x49, 0x48, 0x44, 0x52, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
  0x08, 0x06, 0x00, 0x00, 0x00, 0x1f, 0x15, 0xc4, 0x89,
]);

export function arquivoPng(nome = "print.png") {
  return new File([PNG_1X1], nome, { type: "image/png" });
}

/**
 * Resposta do /enhance com os cabeçalhos X-* que o app lê.
 * `warning` é código, como o backend manda.
 */
export function respostaEnhance({
  mode = "color",
  strength = "medium",
  score = "0.66",
  warning = null,
  hash = "abcdef0123456789",
  sha256 = "abcdef0123456789" + "0".repeat(48),
  versao = "2.0.0",
  motivo = null,
  motivoSinal = null,
  width = "2400",
  height = "1200",
} = {}) {
  const headers = new Headers({
    "Content-Type": "image/png",
    "X-Image-Width": width,
    "X-Image-Height": height,
    "X-Image-Mode": mode,
    "X-Image-Strength": strength,
    "X-Quality-Score": score,
    "X-Scale-Factor": "2.00",
    "X-Processing-Time-Ms": "310",
    "X-File-Hash": hash,
    "X-Pipeline-Version": versao,
  });
  if (sha256) headers.set("X-Original-SHA256", sha256);
  if (motivo) headers.set("X-Mode-Reason", motivo);
  if (motivoSinal) headers.set("X-Mode-Signal", motivoSinal);
  if (warning) headers.set("X-Quality-Warning", warning);

  return {
    ok: true,
    status: 200,
    headers,
    blob: async () => new Blob([PNG_1X1], { type: "image/png" }),
  };
}

/** Erro no formato do backend: código legível por máquina + mensagem pt-BR. */
export function respostaErro(status, codigo, mensagem, dados) {
  return {
    ok: false,
    status,
    headers: new Headers(),
    json: async () => ({ detail: { codigo, mensagem, dados } }),
  };
}

/** Instala um fetch falso que devolve as respostas na ordem dada. */
export function mockFetch(...respostas) {
  const fn = vi.fn();
  respostas.forEach((r) => fn.mockResolvedValueOnce(r));
  fn.mockResolvedValue(respostaEnhance());
  vi.stubGlobal("fetch", fn);
  return fn;
}

/** Dispara um Ctrl+V com imagem, como o navegador faria. */
export function colarImagem(nomeOuArquivo = "colado.png") {
  const arquivo =
    typeof nomeOuArquivo === "string" ? arquivoPng(nomeOuArquivo) : nomeOuArquivo;
  const evento = new Event("paste", { bubbles: true, cancelable: true });
  evento.clipboardData = {
    items: [{ type: "image/png", getAsFile: () => arquivo }],
  };
  fireEvent(window, evento);
  return arquivo;
}
