/**
 * Escritor de ZIP mínimo, sem compressão (método "store").
 *
 * Sem dependência externa de propósito: o conteúdo do pacote é PNG, que já é
 * deflate por dentro. Comprimir de novo gastaria CPU do usuário para ganhar
 * ~1% — "store" é a escolha certa aqui, não uma simplificação.
 */

const tabelaCrc = (() => {
  const t = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[i] = c >>> 0;
  }
  return t;
})();

function crc32(bytes) {
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) c = tabelaCrc[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

/** Data/hora no formato MS-DOS que o cabeçalho do ZIP exige. */
function dataDos(d = new Date()) {
  const hora = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1);
  const data = ((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();
  return { hora, data };
}

/** Evita nome duplicado dentro do pacote — o ZIP aceita, os extratores brigam. */
function nomesUnicos(nomes) {
  const vistos = new Map();
  return nomes.map((nome) => {
    const n = (vistos.get(nome) ?? 0) + 1;
    vistos.set(nome, n);
    if (n === 1) return nome;
    const ponto = nome.lastIndexOf(".");
    return ponto > 0
      ? `${nome.slice(0, ponto)} (${n})${nome.slice(ponto)}`
      : `${nome} (${n})`;
  });
}

/**
 * Monta um Blob de ZIP a partir de [{ nome, dados }], onde `dados` é
 * ArrayBuffer ou Uint8Array.
 */
export async function montarZip(arquivos) {
  const codificador = new TextEncoder();
  const nomes = nomesUnicos(arquivos.map((a) => a.nome));
  const { hora, data } = dataDos();

  const locais = [];
  const central = [];
  let deslocamento = 0;

  for (let i = 0; i < arquivos.length; i++) {
    const conteudo = new Uint8Array(
      arquivos[i].dados instanceof Uint8Array
        ? arquivos[i].dados
        : await new Blob([arquivos[i].dados]).arrayBuffer()
    );
    const nome = codificador.encode(nomes[i]);
    const crc = crc32(conteudo);

    const cabecalho = new DataView(new ArrayBuffer(30));
    cabecalho.setUint32(0, 0x04034b50, true); // assinatura local
    cabecalho.setUint16(4, 20, true); // versão necessária
    cabecalho.setUint16(6, 0x0800, true); // bit 11: nome em UTF-8
    cabecalho.setUint16(8, 0, true); // método: store
    cabecalho.setUint16(10, hora, true);
    cabecalho.setUint16(12, data, true);
    cabecalho.setUint32(14, crc, true);
    cabecalho.setUint32(18, conteudo.length, true); // comprimido
    cabecalho.setUint32(22, conteudo.length, true); // original
    cabecalho.setUint16(26, nome.length, true);
    cabecalho.setUint16(28, 0, true); // sem campo extra
    locais.push(new Uint8Array(cabecalho.buffer), nome, conteudo);

    const entrada = new DataView(new ArrayBuffer(46));
    entrada.setUint32(0, 0x02014b50, true); // assinatura central
    entrada.setUint16(4, 20, true); // versão de criação
    entrada.setUint16(6, 20, true); // versão necessária
    entrada.setUint16(8, 0x0800, true);
    entrada.setUint16(10, 0, true);
    entrada.setUint16(12, hora, true);
    entrada.setUint16(14, data, true);
    entrada.setUint32(16, crc, true);
    entrada.setUint32(20, conteudo.length, true);
    entrada.setUint32(24, conteudo.length, true);
    entrada.setUint16(28, nome.length, true);
    entrada.setUint16(30, 0, true);
    entrada.setUint16(32, 0, true);
    entrada.setUint16(34, 0, true);
    entrada.setUint16(36, 0, true);
    entrada.setUint32(38, 0, true);
    entrada.setUint32(42, deslocamento, true);
    central.push(new Uint8Array(entrada.buffer), nome);

    deslocamento += 30 + nome.length + conteudo.length;
  }

  const tamanhoCentral = central.reduce((s, p) => s + p.length, 0);
  const fim = new DataView(new ArrayBuffer(22));
  fim.setUint32(0, 0x06054b50, true);
  fim.setUint16(4, 0, true);
  fim.setUint16(6, 0, true);
  fim.setUint16(8, arquivos.length, true);
  fim.setUint16(10, arquivos.length, true);
  fim.setUint32(12, tamanhoCentral, true);
  fim.setUint32(16, deslocamento, true);
  fim.setUint16(20, 0, true);

  return new Blob([...locais, ...central, new Uint8Array(fim.buffer)], {
    type: "application/zip",
  });
}
