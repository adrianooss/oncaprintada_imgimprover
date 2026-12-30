import { useCallback, useEffect, useRef, useState } from "react";
import { melhorarImagem } from "../lib/api.js";
import { baseName, newId } from "../lib/format.js";

/** Teto de itens numa fila. Acima disso a espera deixa de ser aceitável. */
export const LOTE_MAX = 50;

/**
 * Um lote grande pode esbarrar no limite de taxa. O servidor diz quanto falta;
 * esperar e repetir é melhor que devolver metade do relatório com "falhou".
 */
async function comEspera(tentar, ativa) {
  for (let i = 0; ; i++) {
    try {
      return await tentar();
    } catch (err) {
      if (err?.status !== 429 || i >= 3 || !ativa()) throw err;
      await new Promise((r) => setTimeout(r, (err.dados?.segundos ?? 5) * 1000));
    }
  }
}

/**
 * Fila de processamento em lote.
 *
 * Processa em série, um de cada vez. O backend tem semáforo de concorrência e
 * o gargalo é CPU: disparar tudo de uma vez só faria a fila esperar do outro
 * lado, sem terminar antes — e tiraria o servidor de outros usuários.
 *
 * O estado vive num ref espelhado em `useState`. O laço precisa ler e escrever
 * a lista de forma síncrona entre dois `await`; ler de dentro de um updater de
 * `setState` não funciona (o React não o chama na hora, e o StrictMode o chama
 * duas vezes).
 */
export function useLote({ mode, strength, mensagemDeErro }) {
  const [itens, setItens] = useState([]);
  const itensRef = useRef([]);
  const [processando, setProcessando] = useState(false);
  const vez = useRef(0);

  const aplicar = useCallback((proximos) => {
    itensRef.current = proximos;
    setItens(proximos);
  }, []);

  const atualizarItem = useCallback(
    (id, mudanca) => {
      aplicar(itensRef.current.map((i) => (i.id === id ? { ...i, ...mudanca } : i)));
    },
    [aplicar]
  );

  const revogarTudo = useCallback(() => {
    itensRef.current.forEach((i) => i.url && URL.revokeObjectURL(i.url));
  }, []);

  useEffect(
    () => () => {
      vez.current += 1;
      itensRef.current.forEach((i) => i.url && URL.revokeObjectURL(i.url));
      itensRef.current = [];
    },
    []
  );

  const carregar = useCallback(
    (arquivos) => {
      const imagens = Array.from(arquivos).filter((f) => f.type.startsWith("image/"));
      vez.current += 1;
      setProcessando(false);
      revogarTudo();
      aplicar(
        imagens.slice(0, LOTE_MAX).map((file) => ({
          id: newId(),
          file,
          nome: file.name,
          estado: "pendente",
          blob: null,
          url: null,
          meta: null,
          erro: null,
          pedido: null,
          processadoEm: null,
        }))
      );
      return Math.min(imagens.length, LOTE_MAX);
    },
    [aplicar, revogarTudo]
  );

  const mesmoPedido = useCallback(
    (i) => i.pedido?.mode === mode && i.pedido?.strength === strength,
    [mode, strength]
  );

  const processar = useCallback(async () => {
    const minha = ++vez.current;
    const ativa = () => minha === vez.current;
    setProcessando(true);

    // Pronto com a configuração ATUAL não volta para a fila; pronto com outra
    // volta. Sem isso, trocar o modo e clicar de novo não fazia nada.
    const alvos = itensRef.current.filter((i) => i.estado !== "pronto" || !mesmoPedido(i));

    for (const { id, file } of alvos) {
      atualizarItem(id, { estado: "processando", erro: null });
      try {
        const { blob, meta } = await comEspera(
          () => melhorarImagem({ file, fileHash: null, mode, strength }), ativa);
        if (!ativa()) return;
        const anterior = itensRef.current.find((i) => i.id === id)?.url;
        if (anterior) URL.revokeObjectURL(anterior);
        atualizarItem(id, {
          estado: "pronto", blob, url: URL.createObjectURL(blob), meta, erro: null,
          pedido: { mode, strength }, processadoEm: Date.now(),
        });
      } catch (err) {
        if (!ativa()) return;
        atualizarItem(id, { estado: "erro", erro: mensagemDeErro(err) });
      }
    }

    setProcessando(false);
  }, [mode, strength, mensagemDeErro, atualizarItem, mesmoPedido]);

  const parar = useCallback(() => {
    // Um número novo invalida o laço em andamento. Um simples "cancelado" era
    // zerado pelo clique seguinte, e dois laços corriam a mesma fila.
    vez.current += 1;
    setProcessando(false);
  }, []);

  const cancelar = useCallback(() => {
    parar();
    aplicar(itensRef.current.map((i) =>
      i.estado === "processando" ? { ...i, estado: i.blob ? "pronto" : "pendente" } : i));
  }, [aplicar, parar]);

  const limpar = useCallback(() => {
    parar();
    revogarTudo();
    aplicar([]);
  }, [aplicar, parar, revogarTudo]);

  const prontos = itens.filter((i) => i.estado === "pronto");
  const concluidos = itens.filter((i) => i.estado === "pronto" || i.estado === "erro");

  return {
    itens,
    prontos,
    processando,
    faltam: itens.filter((i) => i.estado !== "pronto" || !mesmoPedido(i)).length,
    concluidos: concluidos.length,
    progresso: itens.length ? concluidos.length / itens.length : 0,
    carregar,
    processar,
    cancelar,
    limpar,
    nomeDeSaida: (item) => `oncaprintada_${baseName(item.nome)}.png`,
  };
}
