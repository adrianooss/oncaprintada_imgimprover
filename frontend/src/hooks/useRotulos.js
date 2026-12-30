import { useIdioma } from "../i18n/contexto.js";

/**
 * Rotulos de modo e intensidade traduzidos.
 *
 * "bw" e "scan" tem forma curta para caber nos badges e nos cartoes do
 * historico sem quebrar linha.
 */
export function useRotulos() {
  const { t } = useIdioma();
  return {
    modo: (m) => (m === "bw" || m === "scan" ? t(`modo.curto.${m}`) : t(`modo.${m}`)),
    intensidade: (s) => t(`intensidade.${s}`),
  };
}
