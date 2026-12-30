/**
 * Testes de internacionalização.
 *
 * A lição que justifica estes testes: no projeto anterior deste usuário,
 * adicionar i18n no fim custou 14,7% do esforço total. Aqui ele nasceu junto —
 * e a paridade entre dicionários é o que impede que ele apodreça.
 */
import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import App from "../App.jsx";
import { ProvedorIdioma } from "./index.jsx";
import { IDIOMAS, idiomaInicial, traduzir, CHAVE_ARMAZENAMENTO } from "./contexto.js";
import ptBR from "./pt-BR.js";
import { colarImagem, mockFetch, respostaEnhance, respostaErro } from "../test/helpers.jsx";

const CODIGOS = Object.keys(IDIOMAS);

beforeEach(() => {
  mockFetch();
  try {
    localStorage.clear();
  } catch {
    // armazenamento bloqueado: o teste ainda vale
  }
});

// ---------------------------------------------------------------------------
describe("paridade entre dicionários", () => {
  it.each(CODIGOS)("%s tem exatamente as chaves de pt-BR", (codigo) => {
    const esperadas = Object.keys(ptBR).sort();
    const encontradas = Object.keys(IDIOMAS[codigo]).sort();
    expect(encontradas).toEqual(esperadas);
  });

  it.each(CODIGOS)("%s não tem valor vazio", (codigo) => {
    const vazias = Object.entries(IDIOMAS[codigo])
      .filter(([, v]) => typeof v !== "string" || v.trim() === "")
      .map(([k]) => k);
    expect(vazias).toEqual([]);
  });

  it.each(CODIGOS)("%s preserva os mesmos parâmetros de interpolação", (codigo) => {
    const params = (texto) => (texto.match(/\{(\w+)\}/g) ?? []).sort();
    const divergentes = Object.keys(ptBR).filter(
      (chave) =>
        params(ptBR[chave]).join() !== params(IDIOMAS[codigo][chave]).join()
    );
    expect(divergentes).toEqual([]);
  });
});

// ---------------------------------------------------------------------------
describe("traduzir", () => {
  it("interpola parâmetros nomeados", () => {
    expect(traduzir("pt-BR", "qualidade.rotulo", { valor: 42 })).toBe("Qualidade: 42%");
    expect(traduzir("en", "qualidade.rotulo", { valor: 42 })).toBe("Quality: 42%");
  });

  it("deixa o marcador intacto quando falta o parâmetro", () => {
    expect(traduzir("pt-BR", "qualidade.rotulo", {})).toContain("{valor}");
  });

  it("cai para pt-BR quando a chave falta no idioma", () => {
    expect(traduzir("xx-YY", "acao.download")).toBe(ptBR["acao.download"]);
  });

  it("devolve a própria chave quando ela não existe em lugar nenhum", () => {
    // Interface com uma chave crua é ruim; interface em branco é pior.
    expect(traduzir("pt-BR", "chave.que.nao.existe")).toBe("chave.que.nao.existe");
  });
});

// ---------------------------------------------------------------------------
describe("escolha do idioma inicial", () => {
  it("prefere o que está salvo", () => {
    localStorage.setItem(CHAVE_ARMAZENAMENTO, "es");
    expect(idiomaInicial()).toBe("es");
  });

  it("ignora valor salvo inválido", () => {
    localStorage.setItem(CHAVE_ARMAZENAMENTO, "klingon");
    expect(CODIGOS).toContain(idiomaInicial());
  });

  it("casa pelo idioma base quando a variante não existe", () => {
    // pt-PT não está na lista, mas pt-BR serve melhor que o padrão cego.
    vi.spyOn(navigator, "languages", "get").mockReturnValue(["pt-PT", "en"]);
    expect(idiomaInicial()).toBe("pt-BR");
  });

  it("usa pt-BR quando o navegador não oferece nada compatível", () => {
    vi.spyOn(navigator, "languages", "get").mockReturnValue(["ja-JP"]);
    expect(idiomaInicial()).toBe("pt-BR");
  });

  it("não quebra quando o armazenamento lança", () => {
    // Navegação privativa e políticas corporativas fazem isso acontecer.
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("acesso negado");
    });
    expect(() => idiomaInicial()).not.toThrow();
  });
});

// ---------------------------------------------------------------------------
describe("troca de idioma na interface", () => {
  const renderApp = (idioma) =>
    render(
      <ProvedorIdioma inicial={idioma}>
        <App />
      </ProvedorIdioma>
    );

  it("mostra a interface em inglês", () => {
    renderApp("en");
    expect(screen.getByLabelText("Mode")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enhance" })).toBeInTheDocument();
    expect(screen.getByText("Skip to main content")).toBeInTheDocument();
  });

  it("mostra a interface em espanhol", () => {
    renderApp("es");
    expect(screen.getByLabelText("Modo")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mejorar" })).toBeInTheDocument();
  });

  it("troca o idioma sem recarregar e mantém o estado", async () => {
    const user = userEvent.setup();
    renderApp("pt-BR");

    expect(screen.getByRole("button", { name: "Melhorar" })).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Idioma"), "en");

    expect(screen.getByRole("button", { name: "Enhance" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Melhorar" })).not.toBeInTheDocument();
  });

  it("atualiza o lang do documento — leitor de tela troca de voz", async () => {
    const user = userEvent.setup();
    renderApp("pt-BR");
    expect(document.documentElement.lang).toBe("pt-BR");

    await user.selectOptions(screen.getByLabelText("Idioma"), "es");
    expect(document.documentElement.lang).toBe("es");
  });

  it("guarda a preferência para a próxima visita", async () => {
    const user = userEvent.setup();
    renderApp("pt-BR");
    await user.selectOptions(screen.getByLabelText("Idioma"), "en");
    expect(localStorage.getItem(CHAVE_ARMAZENAMENTO)).toBe("en");
  });

  it("o seletor lista cada idioma no seu próprio nome", () => {
    renderApp("pt-BR");
    const opcoes = [...screen.getByLabelText("Idioma").options].map((o) => o.text);
    expect(opcoes).toEqual(["Português (Brasil)", "English", "Español"]);
  });
});

// ---------------------------------------------------------------------------
describe("erros traduzidos pelo código", () => {
  const renderApp = (idioma) =>
    render(
      <ProvedorIdioma inicial={idioma}>
        <App />
      </ProvedorIdioma>
    );

  async function provocarErro(user, resposta) {
    mockFetch(resposta);
    colarImagem();
    await screen.findByRole("region", { name: /(imagem|imagen) original|original image/i });
    await user.click(screen.getByRole("button", { name: /melhorar|enhance|mejorar/i }));
    return screen.findByRole("alert");
  }

  it.each([
    ["pt-BR", /acima de 40 MP/i],
    ["en", /over 40 MP/i],
    ["es", /más de 40 MP/i],
  ])("mostra o erro no idioma da interface (%s)", async (idioma, esperado) => {
    const user = userEvent.setup();
    renderApp(idioma);
    const alerta = await provocarErro(
      user,
      respostaErro(413, "imagem_grande_demais", "Imagem grande demais.", { limite_mp: 40 })
    );
    expect(alerta).toHaveTextContent(esperado);
  });

  it("interpola os dados que o backend mandou", async () => {
    const user = userEvent.setup();
    renderApp("pt-BR");
    const alerta = await provocarErro(
      user,
      respostaErro(429, "limite_de_taxa", "Muitas requisições.", { segundos: 17 })
    );
    expect(alerta).toHaveTextContent(/17s/);
  });

  it("cai na mensagem do servidor quando o código é desconhecido", async () => {
    // Backend novo, frontend antigo: melhor a mensagem em pt-BR que nada.
    const user = userEvent.setup();
    renderApp("en");
    const alerta = await provocarErro(
      user,
      respostaErro(500, "codigo_que_o_front_nao_conhece", "Falha inesperada no servidor.")
    );
    expect(alerta).toHaveTextContent(/Falha inesperada no servidor/);
  });

  it("todo código de erro do backend tem tradução nos três idiomas", () => {
    // Lista extraída de backend/main.py; se um código novo entrar lá sem
    // tradução aqui, este teste avisa antes de o usuário ver texto cru.
    const codigos = [
      "formato_nao_reconhecido", "tipo_nao_suportado", "arquivo_vazio",
      "arquivo_grande_demais", "imagem_grande_demais",
      "cache_identificador_invalido", "cache_expirado",
      "servidor_ocupado", "limite_de_taxa", "falha_ao_codificar",
    ];
    for (const codigo of codigos) {
      for (const idioma of CODIGOS) {
        expect(IDIOMAS[idioma]).toHaveProperty(`erro.${codigo}`);
      }
    }
  });
});

// ---------------------------------------------------------------------------
describe("motivo da escolha automática", () => {
  /**
   * O backend manda o código (`tela`, `editor`, `papel`) e a interface escreve
   * a frase. Antes ele mandava prosa em português, e o usuário em inglês lia
   * metade da tela no idioma errado.
   */
  const renderApp = (idioma) =>
    render(
      <ProvedorIdioma inicial={idioma}>
        <App />
      </ProvedorIdioma>
    );

  async function processarCom(user, cabecalhos) {
    mockFetch(respostaEnhance(cabecalhos));
    colarImagem();
    await screen.findByRole("region", { name: /(imagem|imagen) original|original image/i });
    await user.click(screen.getByRole("button", { name: /melhorar|enhance|mejorar/i }));
    await screen.findByAltText(/processamento|processing|procesamiento/i);
  }

  it.each([
    ["pt-BR", /captura de tela/i],
    ["en", /screen capture/i],
    ["es", /captura de pantalla/i],
  ])("traduz o motivo 'tela' (%s)", async (idioma, esperado) => {
    const user = userEvent.setup();
    renderApp(idioma);
    await processarCom(user, { motivo: "tela" });
    expect(document.querySelector(".quality-badge-motivo")).toHaveTextContent(esperado);
  });

  it("interpola o sinal medido no motivo", async () => {
    const user = userEvent.setup();
    renderApp("pt-BR");
    await processarCom(user, { mode: "scan", motivo: "papel", motivoSinal: "7.4" });

    const badge = document.querySelector(".quality-badge-motivo");
    expect(badge).toHaveTextContent(/pouca área lisa \(7\.4%\)/i);
  });

  it("todo código de motivo do backend tem tradução nos três idiomas", () => {
    for (const codigo of ["tela", "editor", "papel"]) {
      for (const idioma of CODIGOS) {
        expect(IDIOMAS[idioma]).toHaveProperty(`motivo.${codigo}`);
      }
    }
  });

  it("nenhuma frase do motivo vaza do backend para a tela", async () => {
    const user = userEvent.setup();
    renderApp("en");
    await processarCom(user, { motivo: "editor", motivoSinal: "63" });

    const badge = document.querySelector(".quality-badge-motivo");
    expect(badge.textContent).not.toMatch(/parece|fundo|área/i);
    expect(badge).toHaveTextContent(/mostly dark background \(63%\)/i);
  });
});

// ---------------------------------------------------------------------------
describe("singular e plural", () => {
  it("usa a chave _um quando total é 1", () => {
    expect(traduzir("pt-BR", "conferencia.temSuspeitas", { total: 1, media: 90 }))
      .toMatch(/^1 trecho com/);
    expect(traduzir("en", "conferencia.temSuspeitas", { total: 1, media: 90 }))
      .toMatch(/^1 item read/);
  });

  it("usa o plural para qualquer outro total", () => {
    for (const total of [0, 2, 17]) {
      expect(traduzir("en", "conferencia.temSuspeitas", { total, media: 90 }))
        .toMatch(/items read/);
    }
  });

  it("cai no plural quando não existe forma singular para a chave", () => {
    // `historico.titulo` não tem `_um`: "(1)" já lê bem.
    expect(traduzir("pt-BR", "historico.titulo", { total: 1 }))
      .toBe("Histórico da sessão (1)");
  });

  it.each(CODIGOS)("%s tem todas as formas _um que o pt-BR tem", (codigo) => {
    const singulares = Object.keys(ptBR).filter((k) => k.endsWith("_um"));
    expect(singulares.length).toBeGreaterThan(0);
    for (const chave of singulares) {
      expect(IDIOMAS[codigo]).toHaveProperty(chave);
    }
  });
});
