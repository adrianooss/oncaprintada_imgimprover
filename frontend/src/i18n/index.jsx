import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CHAVE_ARMAZENAMENTO,
  ContextoIdioma,
  idiomaInicial,
  traduzir,
} from "./contexto.js";

export function ProvedorIdioma({ children, inicial }) {
  const [idioma, definirIdioma] = useState(() => inicial ?? idiomaInicial());

  useEffect(() => {
    document.documentElement.lang = idioma;
    try {
      localStorage.setItem(CHAVE_ARMAZENAMENTO, idioma);
    } catch {
      // preferência não persiste; a sessão atual continua no idioma escolhido
    }
  }, [idioma]);

  const t = useCallback(
    (chave, parametros) => traduzir(idioma, chave, parametros),
    [idioma]
  );

  const valor = useMemo(() => ({ idioma, definirIdioma, t }), [idioma, t]);

  return <ContextoIdioma.Provider value={valor}>{children}</ContextoIdioma.Provider>;
}
