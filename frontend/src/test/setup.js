import "@testing-library/jest-dom/vitest";
import * as matchers from "vitest-axe/matchers";
import { expect, afterEach, beforeEach, vi } from "vitest";
import { cleanup } from "@testing-library/react";

expect.extend(matchers);

/**
 * Contador de Object URLs.
 *
 * O jsdom não implementa createObjectURL/revokeObjectURL, então precisamos de
 * um duplo de qualquer jeito. Aproveitamos para instrumentá-lo: `objectUrls`
 * expõe quantos handles estão vivos, e é isso que prova que o vazamento de
 * memória — o defeito que travava a aba depois de alguns prints — não voltou.
 */
export const objectUrls = {
  criadas: [],
  revogadas: [],
  get vivas() {
    return this.criadas.filter((u) => !this.revogadas.includes(u));
  },
  reset() {
    this.criadas = [];
    this.revogadas = [];
  },
};

let contador = 0;

beforeEach(() => {
  objectUrls.reset();
  contador = 0;

  URL.createObjectURL = vi.fn(() => {
    const url = `blob:teste/${++contador}`;
    objectUrls.criadas.push(url);
    return url;
  });

  URL.revokeObjectURL = vi.fn((url) => {
    objectUrls.revogadas.push(url);
  });

  // jsdom não tem estas duas; o lightbox e o auto-enhance dependem delas.
  if (!globalThis.requestAnimationFrame) {
    globalThis.requestAnimationFrame = (cb) => setTimeout(() => cb(0), 0);
    globalThis.cancelAnimationFrame = (id) => clearTimeout(id);
  }
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
