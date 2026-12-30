import { useEffect, useState } from "react";

const CONSULTA = "(prefers-reduced-motion: reduce)";

/**
 * O flash de pelo de onça é um efeito de tela cheia com alto contraste — o tipo
 * de coisa que dispara enxaqueca e sintoma vestibular. Quem pediu menos
 * movimento no sistema não deve vê-lo.
 */
export function usePrefereMenosMovimento() {
  const [prefere, setPrefere] = useState(
    () => globalThis.matchMedia?.(CONSULTA).matches ?? false
  );

  useEffect(() => {
    const mq = globalThis.matchMedia?.(CONSULTA);
    if (!mq) return;
    const aoMudar = (e) => setPrefere(e.matches);
    mq.addEventListener("change", aoMudar);
    return () => mq.removeEventListener("change", aoMudar);
  }, []);

  return prefere;
}
