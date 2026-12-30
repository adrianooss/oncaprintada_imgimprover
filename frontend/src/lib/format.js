export function formatSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / 1048576).toFixed(1) + " MB";
}

// crypto.randomUUID só existe em contexto seguro. Servido por http num IP de
// rede local ele é undefined, e o histórico quebraria com TypeError.
export function newId() {
  const c = globalThis.crypto;
  if (c && typeof c.randomUUID === "function") return c.randomUUID();
  return `id-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function baseName(name) {
  return (name || "documento").replace(/\.[^.]+$/, "");
}

/** Nome de arquivo para o print colado, com carimbo de data legível. */
export function nomeDoColado(mimeType) {
  const ts = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
  const ext = mimeType?.split("/")[1] || "png";
  return `screenshot_${ts}.${ext}`;
}
