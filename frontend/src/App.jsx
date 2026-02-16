import { useState, useRef, useCallback, useEffect } from "react";
import "./App.css";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

function formatSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / 1048576).toFixed(1) + " MB";
}

/* ── B2: Accessible tooltip wrapper ── */
function Tooltip({ id, text, children }) {
  return (
    <div className="tooltip-wrapper">
      {children}
      <span id={id} className="tooltip-text" role="tooltip">
        {text}
      </span>
    </div>
  );
}

function App() {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [enhanced, setEnhanced] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [statusMsg, setStatusMsg] = useState("");
  const [mode, setMode] = useState("color");
  const [strength, setStrength] = useState("medium");
  const [dragOver, setDragOver] = useState(false);
  const [lightbox, setLightbox] = useState(null);

  const inputRef = useRef();
  const enhanceBtnRef = useRef();
  const lightboxCloseRef = useRef();
  const lightboxTriggerRef = useRef(); // B4: restore focus on close

  // ── Handle file selection ──
  const handleFile = useCallback((f) => {
    if (!f) return;
    if (!f.type.startsWith("image/")) {
      setError("Arquivo invalido. Selecione uma imagem (PNG, JPEG, WebP ou BMP).");
      return;
    }
    setFile(f);
    setPreview(URL.createObjectURL(f));
    setEnhanced(null);
    setError(null);
    setStatusMsg(`Imagem "${f.name}" carregada. Pressione Enter para melhorar.`);
  }, []);

  // Auto-focus "Melhorar" when a file is loaded
  useEffect(() => {
    if (file && enhanceBtnRef.current) {
      requestAnimationFrame(() => enhanceBtnRef.current?.focus());
    }
  }, [file]);

  const handleDrop = useCallback(
    (e) => {
      e.preventDefault();
      setDragOver(false);
      handleFile(e.dataTransfer.files[0]);
    },
    [handleFile]
  );

  // ── Ctrl+V paste ──
  useEffect(() => {
    const handlePaste = (e) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      for (const item of items) {
        if (item.type.startsWith("image/")) {
          e.preventDefault();
          const blob = item.getAsFile();
          const ts = new Date()
            .toISOString()
            .replace(/[:.]/g, "-")
            .slice(0, 19);
          const ext = item.type.split("/")[1] || "png";
          const named = new File([blob], `screenshot_${ts}.${ext}`, {
            type: item.type,
          });
          handleFile(named);
          break;
        }
      }
    };
    window.addEventListener("paste", handlePaste);
    return () => window.removeEventListener("paste", handlePaste);
  }, [handleFile]);

  // ── B4: Lightbox focus trap + Escape ──
  useEffect(() => {
    if (!lightbox) return;

    // Focus the close button when lightbox opens
    requestAnimationFrame(() => lightboxCloseRef.current?.focus());

    const onKey = (e) => {
      if (e.key === "Escape") {
        closeLightbox();
      }
      // Simple focus trap: Tab cycles only on close button inside lightbox
      if (e.key === "Tab") {
        e.preventDefault();
        lightboxCloseRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [lightbox]);

  const openLightbox = (url, triggerEl) => {
    lightboxTriggerRef.current = triggerEl;
    setLightbox(url);
  };

  const closeLightbox = () => {
    setLightbox(null);
    // B4: Restore focus to the element that opened it
    requestAnimationFrame(() => lightboxTriggerRef.current?.focus());
  };

  // ── Enhance ──
  const enhance = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);
    setEnhanced(null);
    setStatusMsg("Processando imagem...");

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch(
        `${API_URL}/enhance?mode=${mode}&strength=${strength}`,
        { method: "POST", body: formData }
      );

      if (!res.ok) {
        // A3: Parse backend error detail
        let detail = `Erro no servidor: ${res.status}`;
        try {
          const body = await res.json();
          if (body.detail) detail = body.detail;
        } catch {
          /* ignore parse errors */
        }
        throw new Error(detail);
      }

      const blob = await res.blob();
      const w = res.headers.get("X-Image-Width");
      const h = res.headers.get("X-Image-Height");
      setEnhanced(URL.createObjectURL(blob));

      const dims = w && h ? ` Dimensoes: ${w}x${h}px.` : "";
      setStatusMsg(`Imagem melhorada com sucesso.${dims} Use o botao Download para salvar.`);
    } catch (err) {
      setError(err.message || "Falha ao processar imagem. Tente novamente.");
      setStatusMsg("");
    } finally {
      setLoading(false);
    }
  };

  const download = () => {
    if (!enhanced) return;
    const a = document.createElement("a");
    a.href = enhanced;
    a.download = `oncaprintada_${file?.name || "document"}.png`;
    a.click();
  };

  const reset = () => {
    setFile(null);
    setPreview(null);
    setEnhanced(null);
    setError(null);
    setStatusMsg("");
  };

  // B3: Upload zone keyboard handler
  const uploadKeyDown = (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      inputRef.current?.click();
    }
  };

  return (
    <>
      {/* B6: Skip link */}
      <a className="skip-link" href="#main-content">
        Ir para conteudo principal
      </a>

      <div className="app">
        {/* ── Header ── */}
        <header className="header">
          <img src="/logo.svg" alt="" className="header-logo" />
          <div className="header-text">
            <h1>Onca Printada</h1>
            <p>Melhore screenshots de sistemas contabeis e documentos</p>
          </div>
        </header>

        {/* B6: Main landmark */}
        <main id="main-content">
          {/* ── Controls ── */}
          <div className="controls" role="toolbar" aria-label="Configuracoes de processamento">
            {/* B1+B2: label with htmlFor + accessible tooltip */}
            <Tooltip id="tip-mode" text="Colorido: mantem cores. P&B: texto mais limpo. Alto Contraste: maximo contraste para acessibilidade. Scan: para fotos de papel impresso.">
              <div className="control-group">
                <label htmlFor="select-mode">Modo</label>
                <select
                  id="select-mode"
                  value={mode}
                  onChange={(e) => setMode(e.target.value)}
                  aria-describedby="tip-mode"
                >
                  <option value="color">Colorido</option>
                  <option value="bw">Preto & Branco</option>
                  <option value="highcontrast">Alto Contraste</option>
                  <option value="scan">Scan de Papel</option>
                </select>
              </div>
            </Tooltip>

            {mode !== "scan" && (
              <Tooltip id="tip-strength" text="Leve: ajuste sutil, preserva detalhes. Media: equilibrio ideal. Forte: maximo contraste e nitidez.">
                <div className="control-group">
                  <label htmlFor="select-strength">Intensidade</label>
                  <select
                    id="select-strength"
                    value={strength}
                    onChange={(e) => setStrength(e.target.value)}
                    aria-describedby="tip-strength"
                  >
                    <option value="light">Leve</option>
                    <option value="medium">Media</option>
                    <option value="heavy">Forte</option>
                  </select>
                </div>
              </Tooltip>
            )}

            <div className="control-actions">
              <Tooltip id="tip-enhance" text="Processa a imagem com as configuracoes escolhidas">
                <button
                  ref={enhanceBtnRef}
                  className="btn btn-primary"
                  onClick={enhance}
                  disabled={!file || loading}
                  aria-describedby="tip-enhance"
                >
                  {loading ? "Processando..." : "Melhorar"}
                </button>
              </Tooltip>

              {enhanced && (
                <Tooltip id="tip-download" text="Salva a imagem melhorada no seu computador como PNG">
                  <button
                    className="btn btn-download"
                    onClick={download}
                    aria-describedby="tip-download"
                  >
                    Download
                  </button>
                </Tooltip>
              )}

              {file && (
                <Tooltip id="tip-clear" text="Remove a imagem atual e volta a tela inicial">
                  <button
                    className="btn"
                    onClick={reset}
                    aria-describedby="tip-clear"
                  >
                    Limpar
                  </button>
                </Tooltip>
              )}
            </div>
          </div>

          {/* B5: Live region for status messages */}
          <div aria-live="polite" aria-atomic="true" className="sr-only">
            {statusMsg}
          </div>

          {/* ── Loading ── */}
          {loading && (
            <div className="loading-bar" role="progressbar" aria-label="Processando imagem">
              <div className="fill" />
            </div>
          )}

          {/* B5: Error with role=alert */}
          {error && (
            <div className="status-error" role="alert">
              {error}
            </div>
          )}

          {/* ── Upload zone (B3) ── */}
          {!file && (
            <div
              className={`upload-zone ${dragOver ? "drag-over" : ""}`}
              role="button"
              tabIndex={0}
              aria-label="Area de upload. Clique, arraste uma imagem ou pressione Ctrl+V para colar um print screen"
              onClick={() => inputRef.current?.click()}
              onKeyDown={uploadKeyDown}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={handleDrop}
            >
              <input
                ref={inputRef}
                type="file"
                accept="image/*"
                aria-hidden="true"
                tabIndex={-1}
                onChange={(e) => handleFile(e.target.files[0])}
              />
              <div className="upload-content">
                <img src="/logo.svg" alt="" className="upload-logo" />
                <p className="label">
                  <strong>Clique aqui</strong> ou arraste uma imagem
                  <br />
                  ou <span className="shortcut">Ctrl+V</span> para colar print screen
                </p>
              </div>
            </div>
          )}

          {/* ── Side-by-side comparison (B7) ── */}
          {file && (
            <div className="compare">
              <section className="panel" role="region" aria-label="Imagem original">
                <div className="panel-header">
                  <span>Original</span>
                  <span>{formatSize(file.size)}</span>
                </div>
                <div className="panel-body">
                  {/* B8: image as button, keyboard accessible */}
                  <div
                    className="img-button"
                    role="button"
                    tabIndex={0}
                    aria-label="Ampliar imagem original"
                    onClick={(e) => openLightbox(preview, e.currentTarget)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        openLightbox(preview, e.currentTarget);
                      }
                    }}
                  >
                    <img src={preview} alt="Imagem original carregada pelo usuario" />
                  </div>
                </div>
              </section>

              <section className="panel" role="region" aria-label="Imagem melhorada">
                <div className="panel-header">
                  <span>Melhorado</span>
                  {enhanced && <span>PNG</span>}
                </div>
                <div className="panel-body">
                  {enhanced ? (
                    <div
                      className="img-button"
                      role="button"
                      tabIndex={0}
                      aria-label="Ampliar imagem melhorada"
                      onClick={(e) => openLightbox(enhanced, e.currentTarget)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          openLightbox(enhanced, e.currentTarget);
                        }
                      }}
                    >
                      <img src={enhanced} alt="Imagem apos processamento de melhoria" />
                    </div>
                  ) : (
                    <div className="placeholder">
                      {loading
                        ? "Processando..."
                        : 'Clique "Melhorar" ou pressione Enter'}
                    </div>
                  )}
                </div>
              </section>
            </div>
          )}
        </main>
      </div>

      {/* ── B4: Lightbox as dialog ── */}
      {lightbox && (
        <div
          className="lightbox"
          role="dialog"
          aria-modal="true"
          aria-label="Visualizacao ampliada da imagem"
          onClick={closeLightbox}
        >
          <button
            ref={lightboxCloseRef}
            className="lightbox-close"
            onClick={closeLightbox}
            aria-label="Fechar visualizacao"
          >
            &times;
          </button>
          <div
            className="lightbox-content"
            onClick={(e) => e.stopPropagation()}
          >
            <img src={lightbox} alt="Imagem ampliada" />
            <span className="lightbox-hint">
              Esc para fechar
            </span>
          </div>
        </div>
      )}
    </>
  );
}

export default App;
