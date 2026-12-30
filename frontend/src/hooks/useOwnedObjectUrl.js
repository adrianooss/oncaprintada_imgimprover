import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Object URL de dono único: trocar o valor revoga o anterior e o desmonte
 * revoga o que sobrou. Cada URL tem exatamente um dono, então revogar nunca
 * derruba uma imagem que ainda está na tela. (R6)
 */
export function useOwnedObjectUrl() {
  const ref = useRef(null);
  const [url, setUrl] = useState(null);

  const set = useCallback((source) => {
    if (ref.current) URL.revokeObjectURL(ref.current);
    const next = source ? URL.createObjectURL(source) : null;
    ref.current = next;
    setUrl(next);
    return next;
  }, []);

  useEffect(
    () => () => {
      if (ref.current) URL.revokeObjectURL(ref.current);
    },
    []
  );

  return [url, set];
}
