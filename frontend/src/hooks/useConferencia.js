import { useCallback, useRef, useState } from "react";
import { conferirLeitura } from "../lib/api.js";
import { useMensagemDeErro } from "./useMensagemDeErro.js";

/**
 * Estado da conferência de leitura.
 *
 * Vive fora do caminho principal de propósito: conferir custa segundos de CPU
 * no servidor e só faz sentido quando o usuário já decidiu usar aquele
 * resultado num documento.
 */
export function useConferencia() {
  const mensagemDeErro = useMensagemDeErro();
  const [resultado, setResultado] = useState(null);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState(null);
  const [aberta, setAberta] = useState(false);
  // Cada pedido tem um número; resposta de pedido velho é ignorada. Sem isso, a
  // conferência da imagem anterior marcava trechos em cima da nova.
  const vez = useRef(0);

  const conferir = useCallback(
    async ({ fileHash, mode, strength }) => {
      if (!fileHash) return;
      const minha = ++vez.current;
      setAberta(true);
      setCarregando(true);
      setErro(null);
      setResultado(null);
      try {
        const lido = await conferirLeitura({ fileHash, mode, strength });
        if (minha === vez.current) setResultado(lido);
      } catch (err) {
        if (minha === vez.current) setErro(mensagemDeErro(err));
      } finally {
        if (minha === vez.current) setCarregando(false);
      }
    },
    [mensagemDeErro]
  );

  const fechar = useCallback(() => {
    vez.current += 1;
    setCarregando(false);
    setAberta(false);
    setResultado(null);
    setErro(null);
  }, []);

  return { resultado, carregando, erro, aberta, conferir, fechar };
}
