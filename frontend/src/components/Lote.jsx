import { useState } from "react";
import { useIdioma } from "../i18n/contexto.js";
import { useRotulos } from "../hooks/useRotulos.js";
import { montarZip } from "../lib/zip.js";

const ICONE = {
  pendente: "○",
  processando: "◐",
  pronto: "●",
  erro: "×",
};

export function Lote({ lote, aoAmpliar, aoSair, aoMontarPrancha }) {
  const { t } = useIdioma();
  const [empacotando, setEmpacotando] = useState(false);
  const rotulo = useRotulos();
  const { itens, prontos, processando, progresso } = lote;

  const baixarUm = (item) => {
    const a = document.createElement("a");
    a.href = item.url;
    a.download = lote.nomeDeSaida(item);
    a.click();
  };

  const baixarZip = async () => {
    setEmpacotando(true);
    try {
      const zip = await montarZip(
        prontos.map((i) => ({ nome: lote.nomeDeSaida(i), dados: i.blob }))
      );
      const url = URL.createObjectURL(zip);
      const a = document.createElement("a");
      a.href = url;
      a.download = `oncaprintada_lote_${new Date().toISOString().slice(0, 10)}.zip`;
      a.click();
      // Folga de sobra: há navegador que só lê o blob depois de o usuário
      // escolher a pasta, e revogar antes disso cancela o download.
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } finally {
      setEmpacotando(false);
    }
  };

  const pct = Math.round(progresso * 100);

  return (
    <section className="lote" aria-labelledby="lote-heading">
      <div className="lote-header">
        <h2 id="lote-heading" className="lote-heading">
          {t("lote.titulo", { total: itens.length })}
        </h2>
        <div className="lote-acoes">
          {!processando && (
            <button className="btn btn-primary" onClick={lote.processar}
              disabled={lote.faltam === 0}>
              {t("lote.processar")}
            </button>
          )}
          {processando && (
            <button className="btn" onClick={lote.cancelar}>
              {t("lote.cancelar")}
            </button>
          )}
          {prontos.length > 0 && (
            <button className="btn" onClick={aoMontarPrancha}>
              {t("lote.prancha")}
            </button>
          )}
          {prontos.length > 0 && (
            <button className="btn btn-download" onClick={baixarZip} disabled={empacotando}>
              {empacotando
                ? t("lote.empacotando")
                : t("lote.baixarZip", { total: prontos.length })}
            </button>
          )}
          <button className="btn" onClick={aoSair}>{t("acao.limpar")}</button>
        </div>
      </div>

      <div
        className="lote-progresso"
        role="progressbar"
        aria-label={t("lote.progresso")}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
        aria-valuetext={t("lote.progressoTexto", {
          feitos: lote.concluidos,
          total: itens.length,
        })}
      >
        <div className="lote-progresso-fill" style={{ width: `${pct}%` }} />
      </div>

      <ul className="lote-lista" role="list">
        {itens.map((item) => (
          <li key={item.id} className={`lote-item lote-item-${item.estado}`}>
            <span className="lote-estado" aria-hidden="true">{ICONE[item.estado]}</span>

            {item.url ? (
              <button
                className="lote-miniatura"
                onClick={(e) => aoAmpliar(item.url, e.currentTarget)}
                aria-label={t("lote.ampliar", { arquivo: item.nome })}
              >
                <img src={item.url} alt="" loading="lazy" />
              </button>
            ) : (
              <span className="lote-miniatura lote-miniatura-vazia" aria-hidden="true" />
            )}

            <span className="lote-nome" title={item.nome}>{item.nome}</span>

            <span className="lote-situacao">
              {t(`lote.estado.${item.estado}`)}
              {item.meta?.mode && ` · ${rotulo.modo(item.meta.mode)}`}
            </span>

            {item.erro && (
              <span className="lote-erro" role="alert">{item.erro}</span>
            )}

            {item.url && (
              <button className="btn btn-lote-baixar" onClick={() => baixarUm(item)}>
                {t("acao.download")}
              </button>
            )}
          </li>
        ))}
      </ul>

      <p className="rodape-nota">{t("proveniencia.aviso")} {t("privacidade.aviso")}</p>
    </section>
  );
}
