import { useCallback } from "react";
import { useIdioma } from "../i18n/contexto.js";
import { IDIOMAS } from "../i18n/contexto.js";

/**
 * Traduz um erro da API pelo código.
 *
 * Ordem de queda: chave traduzida → mensagem que o servidor mandou (pt-BR) →
 * mensagem genérica. Um código novo no backend nunca deixa a interface muda.
 */
export function useMensagemDeErro() {
  const { t, idioma } = useIdioma();

  return useCallback(
    (err) => {
      const chave = err?.codigo ? `erro.${err.codigo}` : null;
      const conhecida = chave && chave in (IDIOMAS[idioma] ?? {});
      if (conhecida) return t(chave, err.dados);

      // Falha de rede não chega como ErroDaApi: o fetch rejeita antes.
      if (err instanceof TypeError) return t("erro.rede");

      return err?.message || t("erro.generico");
    },
    [t, idioma]
  );
}
