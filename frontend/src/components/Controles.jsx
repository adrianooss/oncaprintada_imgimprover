import { useIdioma } from "../i18n/contexto.js";
import { Tooltip } from "./Tooltip.jsx";
import { SeletorIdioma } from "./SeletorIdioma.jsx";

const MODOS = ["auto", "color", "bw", "highcontrast", "text", "scan"];
const INTENSIDADES = ["auto", "light", "medium", "heavy"];

export function Controles({
  mode, setMode, strength, setStrength,
  autoEnhance, setAutoEnhance,
  onMelhorar, onDownload, onLimpar, onConferir, onCopiar, copiado,
  temArquivo, temResultado, carregando, configAlterada,
  botaoRef,
}) {
  const { t } = useIdioma();

  const rotuloBotao = carregando
    ? t("acao.processando")
    : configAlterada
      ? t("acao.reprocessar")
      : t("acao.melhorar");

  return (
    <div className="controls" role="group" aria-label={t("controles.grupo")}>
      <Tooltip id="tip-mode" text={t("controles.modo.dica")}>
        <div className="control-group">
          <label htmlFor="select-mode">{t("controles.modo")}</label>
          <select
            id="select-mode" value={mode}
            onChange={(e) => setMode(e.target.value)}
            aria-describedby="tip-mode"
          >
            {MODOS.map((m) => (
              <option key={m} value={m}>{t(`modo.${m}`)}</option>
            ))}
          </select>
        </div>
      </Tooltip>

      {mode !== "scan" && (
        <Tooltip id="tip-strength" text={t("controles.intensidade.dica")}>
          <div className="control-group">
            <label htmlFor="select-strength">{t("controles.intensidade")}</label>
            <select
              id="select-strength" value={strength}
              onChange={(e) => setStrength(e.target.value)}
              aria-describedby="tip-strength"
            >
              {INTENSIDADES.map((s) => (
                <option key={s} value={s}>{t(`intensidade.${s}`)}</option>
              ))}
            </select>
          </div>
        </Tooltip>
      )}

      <Tooltip id="tip-auto" text={t("controles.auto.dica")}>
        <label className="auto-enhance-toggle">
          <input
            type="checkbox"
            checked={autoEnhance}
            onChange={(e) => setAutoEnhance(e.target.checked)}
            aria-describedby="tip-auto"
            aria-label={t("controles.auto.rotulo")}
          />
          <span className="auto-enhance-check" />
          <span className="auto-enhance-label">{t("controles.auto")}</span>
        </label>
      </Tooltip>

      <SeletorIdioma />

      <div className="control-actions">
        <Tooltip id="tip-enhance" text={t("acao.melhorar.dica")}>
          <button
            ref={botaoRef} className="btn btn-primary"
            onClick={onMelhorar} disabled={!temArquivo || carregando}
            aria-describedby="tip-enhance"
          >
            {rotuloBotao}
          </button>
        </Tooltip>

        {temResultado && (
          <Tooltip id="tip-download" text={t("acao.download.dica")}>
            <button className="btn btn-download" onClick={onDownload}
              aria-describedby="tip-download">
              {t("acao.download")}
            </button>
          </Tooltip>
        )}

        {temResultado && onCopiar && (
          <Tooltip id="tip-copiar" text={t("acao.copiar.dica")}>
            <button className="btn btn-download" onClick={onCopiar}
              aria-describedby="tip-copiar">
              {t(copiado ? "acao.copiado" : "acao.copiar")}
            </button>
          </Tooltip>
        )}

        {temResultado && onConferir && (
          <Tooltip id="tip-conferir" text={t("conferencia.acao.dica")}>
            <button className="btn" onClick={onConferir} aria-describedby="tip-conferir">
              {t("conferencia.acao")}
            </button>
          </Tooltip>
        )}

        {temArquivo && (
          <Tooltip id="tip-clear" text={t("acao.limpar.dica")}>
            <button className="btn" onClick={onLimpar} aria-describedby="tip-clear">
              {t("acao.limpar")}
            </button>
          </Tooltip>
        )}
      </div>
    </div>
  );
}
