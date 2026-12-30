import { useIdioma } from "../i18n/contexto.js";
import { Tooltip } from "./Tooltip.jsx";
import { useRotulos } from "../hooks/useRotulos.js";

export function Historico({ entradas, aberto, setAberto, aoRestaurar, aoLimpar }) {
  const { t, idioma } = useIdioma();
  const rotulo = useRotulos();
  if (entradas.length === 0) return null;

  const descricao = (e) => {
    const base = {
      arquivo: e.fileName,
      modo: rotulo.modo(e.processedWith.mode),
      intensidade: rotulo.intensidade(e.processedWith.strength),
    };
    return e.qualityInfo.score !== undefined
      ? t("historico.restaurarComQualidade", {
          ...base, qualidade: Math.round(e.qualityInfo.score * 100),
        })
      : t("historico.restaurar", base);
  };

  return (
    <section className="history-section" aria-labelledby="history-heading">
      <div className="history-header">
        {/* O botao vai DENTRO do heading: h2 dentro de button e HTML invalido
            e some da arvore de acessibilidade. (R9) */}
        <h2 id="history-heading" className="history-heading">
          <button
            className="history-toggle"
            onClick={() => setAberto((v) => !v)}
            aria-expanded={aberto}
            aria-controls="history-list"
          >
            <span className="history-toggle-icon" aria-hidden="true">
              {aberto ? "▼" : "▶"}
            </span>
            {t("historico.titulo", { total: entradas.length })}
          </button>
        </h2>
        <Tooltip id="tip-clear-history" text={t("historico.limpar.dica")}>
          <button className="btn btn-clear-history" onClick={aoLimpar}
            aria-describedby="tip-clear-history">
            {t("acao.limpar")}
          </button>
        </Tooltip>
      </div>

      {aberto && (
        <ul id="history-list" className="history-list" role="list"
          aria-label={t("historico.lista")}>
          {entradas.map((entrada) => (
            <li key={entrada.id} className="history-item">
              <button
                className="history-card"
                onClick={() => aoRestaurar(entrada)}
                aria-label={descricao(entrada)}
              >
                <img src={entrada.enhancedUrl} alt="" className="history-thumb" loading="lazy" />
                <div className="history-meta">
                  <span className="history-filename" title={entrada.fileName}>
                    {entrada.fileName}
                  </span>
                  <span className="history-details">
                    {rotulo.modo(entrada.processedWith.mode)}
                    {" / "}
                    {rotulo.intensidade(entrada.processedWith.strength)}
                    {entrada.qualityInfo.score !== undefined &&
                      ` · ${Math.round(entrada.qualityInfo.score * 100)}%`}
                  </span>
                  <time
                    className="history-time"
                    dateTime={new Date(entrada.timestamp).toISOString()}
                  >
                    {new Date(entrada.timestamp).toLocaleTimeString(idioma, {
                      hour: "2-digit", minute: "2-digit", second: "2-digit",
                    })}
                  </time>
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
