import { createContext, useContext } from "react";
import ptBR from "./pt-BR.js";
import en from "./en.js";
import es from "./es.js";

export const IDIOMAS = { "pt-BR": ptBR, en, es };
export const IDIOMA_PADRAO = "pt-BR";
export const CHAVE_ARMAZENAMENTO = "onca.idioma";

export const ContextoIdioma = createContext(null);

/** Escolhe o idioma pela preferência salva, senão pelo navegador. */
export function idiomaInicial() {
  try {
    const salvo = localStorage.getItem(CHAVE_ARMAZENAMENTO);
    if (salvo && IDIOMAS[salvo]) return salvo;
  } catch {
    // navegação privativa ou armazenamento bloqueado: segue para o navegador
  }
  const preferidos = globalThis.navigator?.languages ?? [];
  for (const tag of preferidos) {
    if (IDIOMAS[tag]) return tag;
    const base = tag.split("-")[0];
    const compativel = Object.keys(IDIOMAS).find((k) => k.split("-")[0] === base);
    if (compativel) return compativel;
  }
  return IDIOMA_PADRAO;
}

/**
 * Traduz uma chave, interpolando {parametros}.
 *
 * Cai para pt-BR e depois para a própria chave: interface sem texto é pior que
 * interface com uma palavra no idioma errado.
 */
export function traduzir(idioma, chave, parametros) {
  const dic = IDIOMAS[idioma] ?? {};
  const padrao = IDIOMAS[IDIOMA_PADRAO];

  // Português, inglês e espanhol distinguem só singular de plural, e o
  // parâmetro que conta chama-se sempre `total`. Uma chave `<chave>_um` cobre
  // o caso de 1 onde ele soa errado ("1 items", "1 trechos").
  const chaveSingular =
    Number(parametros?.total) === 1 ? `${chave}_um` : null;

  const texto =
    (chaveSingular && (dic[chaveSingular] ?? padrao[chaveSingular])) ??
    dic[chave] ?? padrao[chave] ?? chave;
  if (!parametros) return texto;
  return texto.replace(/\{(\w+)\}/g, (bruto, nome) =>
    parametros[nome] !== undefined ? String(parametros[nome]) : bruto
  );
}

export function useIdioma() {
  const ctx = useContext(ContextoIdioma);
  if (!ctx) throw new Error("useIdioma precisa estar dentro de ProvedorIdioma");
  return ctx;
}
