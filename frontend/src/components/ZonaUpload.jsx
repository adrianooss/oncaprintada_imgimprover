import { useIdioma } from "../i18n/contexto.js";

export function ZonaUpload({ inputRef, aoEscolher, arrastando, setArrastando, aoSoltar }) {
  const { t } = useIdioma();

  const aoTeclar = (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      inputRef.current?.click();
    }
  };

  return (
    <>
      {/* Fora do role="button": controle interativo dentro de outro controle é
          HTML inválido e confunde leitores de tela. (R9) */}
      <input
        ref={inputRef} type="file" accept="image/*" multiple
        className="sr-only-input" tabIndex={-1}
        aria-label={t("upload.selecionar")}
        onChange={(e) => aoEscolher(e.target.files, false)}
      />
      <div
        className={`upload-zone ${arrastando ? "drag-over" : ""}`}
        role="button" tabIndex={0}
        aria-label={t("upload.area")}
        onClick={() => inputRef.current?.click()}
        onKeyDown={aoTeclar}
        onDragOver={(e) => { e.preventDefault(); setArrastando(true); }}
        onDragLeave={() => setArrastando(false)}
        onDrop={aoSoltar}
      >
        <div className="upload-content">
          <img src="/favicon.svg" alt="" className="upload-logo" />
          <p className="label">
            <strong>{t("upload.clique")}</strong>{t("upload.ouArraste")}
            <br />
            {t("upload.ou")}<span className="shortcut">Ctrl+V</span>{t("upload.colar")}
          </p>
        </div>
      </div>
    </>
  );
}
