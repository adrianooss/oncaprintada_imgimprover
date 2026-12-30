// Padrão de produção: o proxy /api do nginx, mesma origem. O `npm run dev`
// sobrescreve via frontend/.env.development.
export const API_URL = import.meta.env.VITE_API_URL || "/api";

function lerMetadados(res) {
  const num = (h) => {
    const v = res.headers.get(h);
    return v === null ? undefined : Number(v);
  };
  return {
    largura: num("X-Image-Width"),
    altura: num("X-Image-Height"),
    hash: res.headers.get("X-File-Hash"),
    sha256: res.headers.get("X-Original-SHA256"),
    mode: res.headers.get("X-Image-Mode"),
    strength: res.headers.get("X-Image-Strength"),
    score: num("X-Quality-Score"),
    scale: num("X-Scale-Factor"),
    time: num("X-Processing-Time-Ms"),
    versao: res.headers.get("X-Pipeline-Version"),
    // Códigos, não frases: o texto é montado pela interface no idioma dela.
    warning: res.headers.get("X-Quality-Warning"),
    motivo: res.headers.get("X-Mode-Reason"),
    motivoSinal: num("X-Mode-Signal"),
  };
}

/**
 * Erro da API com código traduzível.
 *
 * O backend manda `{ codigo, mensagem, dados }`. A interface traduz pelo
 * `codigo`; a `mensagem` em português é a rede de segurança para um código
 * novo que o frontend ainda não conhece.
 */
export class ErroDaApi extends Error {
  constructor({ codigo, mensagem, dados, status }) {
    super(mensagem || `HTTP ${status}`);
    this.name = "ErroDaApi";
    this.codigo = codigo ?? null;
    this.dados = dados ?? {};
    this.status = status ?? null;
  }
}

async function lancarErro(res) {
  let detail = null;
  try {
    detail = (await res.json())?.detail ?? null;
  } catch {
    // corpo não-JSON (proxy, gateway): sobra o status
  }
  if (detail && typeof detail === "object") {
    throw new ErroDaApi({ ...detail, status: res.status });
  }
  throw new ErroDaApi({
    mensagem: typeof detail === "string" ? detail : null,
    status: res.status,
  });
}

/**
 * Confere se o resultado ficou legível e onde não ficou.
 *
 * Reaproveita o cache do servidor: a imagem já está lá, e conferir é uma ação
 * deliberada do usuário, não parte do caminho de quatro segundos.
 */
export async function conferirLeitura({ fileHash, mode, strength }) {
  const res = await fetch(
    `${API_URL}/conferir?file_hash=${encodeURIComponent(fileHash)}` +
      `&mode=${mode}&strength=${strength}`,
    { method: "POST" }
  );
  if (!res.ok) await lancarErro(res);
  return res.json();
}

/**
 * Processa uma imagem. Tenta o cache do servidor primeiro quando há hash —
 * evita reenviar megabytes só para trocar o modo.
 */
export async function melhorarImagem({ file, fileHash, mode, strength, signal }) {
  let res = null;

  if (fileHash) {
    res = await fetch(
      `${API_URL}/enhance-cached?file_hash=${encodeURIComponent(fileHash)}` +
        `&mode=${mode}&strength=${strength}`,
      { method: "POST", signal }
    );
    if (res.status === 404) res = null; // cache expirou: reenvia
  }

  if (!res) {
    const formData = new FormData();
    formData.append("file", file);
    res = await fetch(`${API_URL}/enhance?mode=${mode}&strength=${strength}`, {
      method: "POST",
      body: formData,
      signal,
    });
  }

  if (!res.ok) await lancarErro(res);

  return { blob: await res.blob(), meta: lerMetadados(res) };
}
