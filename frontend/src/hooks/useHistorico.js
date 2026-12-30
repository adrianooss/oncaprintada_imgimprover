import { useCallback, useEffect, useRef, useState } from "react";
import { newId } from "../lib/format.js";

// Cada resultado guardado segura um PNG ampliado (3–15 MB). Sem teto, uma
// manhã de trabalho enche a memória da aba até o navegador matar. (R7)
export const HISTORY_LIMIT = 20;

function revogar(entrada) {
  URL.revokeObjectURL(entrada.originalUrl);
  URL.revokeObjectURL(entrada.enhancedUrl);
}

/**
 * Histórico da sessão com teto e revogação de URLs na eviction.
 *
 * Mantém um espelho síncrono em ref: a revogação precisa acontecer fora do
 * updater do setState, que o StrictMode chama duas vezes.
 */
export function useHistorico() {
  const [historico, setHistorico] = useState([]);
  const ref = useRef([]);

  useEffect(
    () => () => {
      ref.current.forEach(revogar);
      ref.current = [];
    },
    []
  );

  const registrar = useCallback((dados) => {
    // URLs próprias da entrada (o blob por baixo é compartilhado, o handle
    // custa nada) para que revogar a entrada nunca afete a tela atual.
    const entrada = {
      ...dados,
      id: newId(),
      timestamp: Date.now(),
      originalUrl: URL.createObjectURL(dados.originalFile),
      enhancedUrl: URL.createObjectURL(dados.enhancedBlob),
    };
    const proximo = [entrada, ...ref.current];
    proximo.splice(HISTORY_LIMIT).forEach(revogar);
    ref.current = proximo;
    setHistorico(proximo);
    return entrada;
  }, []);

  const limpar = useCallback(() => {
    ref.current.forEach(revogar);
    ref.current = [];
    setHistorico([]);
  }, []);

  return { historico, registrar, limpar };
}
