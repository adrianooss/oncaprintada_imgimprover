import { IDIOMAS, useIdioma } from "../i18n/contexto.js";

export function SeletorIdioma() {
  const { idioma, definirIdioma, t } = useIdioma();
  return (
    <div className="control-group control-group-idioma">
      <label htmlFor="select-idioma">{t("app.idioma")}</label>
      <select
        id="select-idioma"
        value={idioma}
        onChange={(e) => definirIdioma(e.target.value)}
      >
        {Object.entries(IDIOMAS).map(([codigo, dic]) => (
          <option key={codigo} value={codigo}>
            {dic["idioma.nome"]}
          </option>
        ))}
      </select>
    </div>
  );
}
