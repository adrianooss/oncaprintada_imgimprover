import { useIdioma } from "../i18n/contexto.js";
import { useRotulos } from "../hooks/useRotulos.js";

export function InfoQualidade({ info }) {
  const { t } = useIdioma();
  const rotulo = useRotulos();
  if (!info) return null;

  return (
    <div className="quality-info" role="status">
      {info.warning && (
        <span className="quality-warning">{t(`aviso.${info.warning}`)}</span>
      )}
      {info.motivo && (
        <span className="quality-badge quality-badge-motivo">
          {t("qualidade.motivo", {
            modo: rotulo.modo(info.mode),
            motivo: t(`motivo.${info.motivo}`, { sinal: info.motivoSinal }),
          })}
        </span>
      )}
      {info.mode && (
        <span className="quality-badge">
          {rotulo.modo(info.mode)} / {rotulo.intensidade(info.strength)}
        </span>
      )}
      {info.score !== undefined && (
        <span className="quality-badge" title={t("qualidade.titulo")}>
          {t("qualidade.rotulo", { valor: Math.round(info.score * 100) })}
        </span>
      )}
      {info.scale > 1 && (
        <span className="quality-badge">
          {t("qualidade.escala", { valor: info.scale.toFixed(1) })}
        </span>
      )}
      {info.time ? (
        <span className="quality-badge">{t("qualidade.tempo", { valor: info.time })}</span>
      ) : null}
    </div>
  );
}
