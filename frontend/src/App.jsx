import { useState, useRef, useCallback, useEffect } from "react";
import "./App.css";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

function formatSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / 1048576).toFixed(1) + " MB";
}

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
  const [mode, setMode] = useState("auto");
  const [strength, setStrength] = useState("auto");
  const [dragOver, setDragOver] = useState(false);
  const [lightbox, setLightbox] = useState(null);
  const [fileHash, setFileHash] = useState(null);
  const [qualityInfo, setQualityInfo] = useState(null);
  const [processedWith, setProcessedWith] = useState(null);
  const [autoEnhance, setAutoEnhance] = useState(false);
  const [showFlash, setShowFlash] = useState(false);
  const [history, setHistory] = useState([]);
  const [historyOpen, setHistoryOpen] = useState(true);

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [isPanning, setIsPanning] = useState(false);
  const panStart = useRef({ x: 0, y: 0 });
  const panOffset = useRef({ x: 0, y: 0 });

  const inputRef = useRef();
  const enhanceBtnRef = useRef();
  const lightboxCloseRef = useRef();
  const lightboxTriggerRef = useRef();
  const pendingAutoEnhance = useRef(false);

  // ── Flash de onça ──
  const triggerFlash = useCallback(() => {
    setShowFlash(true);
    setTimeout(() => setShowFlash(false), 800);
  }, []);

  // ── Handle file selection ──
  const handleFile = useCallback((f, fromPaste = false) => {
    if (!f) return;
    if (!f.type.startsWith("image/")) {
      setError("Arquivo inválido. Selecione uma imagem (PNG, JPEG, WebP ou BMP).");
      return;
    }

    setFile(f);
    setPreview(URL.createObjectURL(f));
    setEnhanced(null);
    setError(null);
    setFileHash(null);
    setQualityInfo(null);
    setProcessedWith(null);

    if (autoEnhance && fromPaste) {
      pendingAutoEnhance.current = true;
      setStatusMsg("Imagem colada. Melhorando automaticamente...");
    } else {
      setStatusMsg(`Imagem "${f.name}" carregada. Pressione Enter para melhorar.`);
    }
  }, [autoEnhance, triggerFlash]);

  // Auto-focus or auto-enhance when file loaded
  useEffect(() => {
    if (!file) return;
    if (pendingAutoEnhance.current) {
      pendingAutoEnhance.current = false;
      // Small delay to let state settle
      const t = setTimeout(() => enhance(), 100);
      return () => clearTimeout(t);
    } else if (enhanceBtnRef.current) {
      requestAnimationFrame(() => enhanceBtnRef.current?.focus());
    }
  }, [file]);

  const handleDrop = useCallback(
    (e) => {
      e.preventDefault();
      setDragOver(false);
      handleFile(e.dataTransfer.files[0], false);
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
          handleFile(named, true);
          break;
        }
      }
    };
    window.addEventListener("paste", handlePaste);
    return () => window.removeEventListener("paste", handlePaste);
  }, [handleFile]);

  // ── Lightbox ──
  useEffect(() => {
    if (!lightbox) return;
    setZoom(1);
    setPan({ x: 0, y: 0 });
    requestAnimationFrame(() => lightboxCloseRef.current?.focus());
    const onKey = (e) => {
      if (e.key === "Escape") closeLightbox();
      if (e.key === "Tab") {
        // Focus trap: cycle through all lightbox focusable elements
        const lightboxEl = document.querySelector('.lightbox');
        if (lightboxEl) {
          const focusable = lightboxEl.querySelectorAll('button');
          const arr = Array.from(focusable);
          if (arr.length) {
            const idx = arr.indexOf(document.activeElement);
            e.preventDefault();
            if (e.shiftKey) {
              arr[idx <= 0 ? arr.length - 1 : idx - 1].focus();
            } else {
              arr[idx >= arr.length - 1 ? 0 : idx + 1].focus();
            }
          }
        }
      }
      if (e.key === "+" || e.key === "=") setZoom((z) => Math.min(5, z + 0.5));
      if (e.key === "-") setZoom((z) => Math.max(0.5, z - 0.5));
      if (e.key === "0") { setZoom(1); setPan({ x: 0, y: 0 }); }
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
    requestAnimationFrame(() => lightboxTriggerRef.current?.focus());
  };

  const handleLightboxWheel = (e) => {
    e.preventDefault();
    const delta = e.deltaY > 0 ? -0.3 : 0.3;
    setZoom((z) => {
      const next = Math.max(0.5, Math.min(5, z + delta));
      if (next <= 1) setPan({ x: 0, y: 0 });
      return next;
    });
  };
  const handleLightboxMouseDown = (e) => {
    if (zoom <= 1) return;
    e.preventDefault();
    setIsPanning(true);
    panStart.current = { x: e.clientX, y: e.clientY };
    panOffset.current = { ...pan };
  };
  const handleLightboxMouseMove = (e) => {
    if (!isPanning) return;
    setPan({
      x: panOffset.current.x + (e.clientX - panStart.current.x),
      y: panOffset.current.y + (e.clientY - panStart.current.y),
    });
  };
  const handleLightboxMouseUp = () => setIsPanning(false);
  const handleLightboxDblClick = (e) => {
    e.stopPropagation();
    if (zoom > 1) { setZoom(1); setPan({ x: 0, y: 0 }); }
    else setZoom(2.5);
  };

  // ── Enhance ──
  const enhance = async () => {
    if (!file) return;
    triggerFlash();
    setLoading(true);
    setError(null);
    setEnhanced(null);
    setStatusMsg("Processando imagem...");

    try {
      let res;
      if (fileHash) {
        res = await fetch(
          `${API_URL}/enhance-cached?file_hash=${fileHash}&mode=${mode}&strength=${strength}`,
          { method: "POST" }
        );
        if (res.status === 404) { setFileHash(null); res = null; }
      }
      if (!res) {
        const formData = new FormData();
        formData.append("file", file);
        res = await fetch(
          `${API_URL}/enhance?mode=${mode}&strength=${strength}`,
          { method: "POST", body: formData }
        );
      }
      if (!res.ok) {
        let detail = `Erro no servidor: ${res.status}`;
        try { const body = await res.json(); if (body.detail) detail = body.detail; } catch {}
        throw new Error(detail);
      }

      const blob = await res.blob();
      const w = res.headers.get("X-Image-Width");
      const h = res.headers.get("X-Image-Height");
      const hash = res.headers.get("X-File-Hash");
      const actualMode = res.headers.get("X-Image-Mode");
      const actualStrength = res.headers.get("X-Image-Strength");
      const qualScore = res.headers.get("X-Quality-Score");
      const qualWarning = res.headers.get("X-Quality-Warning");
      const scaleFactor = res.headers.get("X-Scale-Factor");
      const processingTime = res.headers.get("X-Processing-Time-Ms");

      if (hash) setFileHash(hash);
      const enhancedUrl = URL.createObjectURL(blob);
      setEnhanced(enhancedUrl);

      const qi = {};
      if (qualScore) qi.score = parseFloat(qualScore);
      if (qualWarning) qi.warning = qualWarning;
      if (scaleFactor) qi.scale = parseFloat(scaleFactor);
      if (actualMode) qi.mode = actualMode;
      if (actualStrength) qi.strength = actualStrength;
      if (processingTime) qi.time = parseInt(processingTime);
      setQualityInfo(qi);
      const pw = { mode: actualMode, strength: actualStrength };
      setProcessedWith(pw);

      // ── Gravar no histórico da sessão ──
      setHistory(prev => [{
        id: crypto.randomUUID(),
        timestamp: Date.now(),
        fileName: file.name,
        originalUrl: preview,
        enhancedUrl,
        originalFile: file,
        qualityInfo: { ...qi },
        processedWith: { ...pw },
      }, ...prev]);

      const dims = w && h ? ` Dimensões: ${w}×${h}px.` : "";
      const timeStr = processingTime ? ` Tempo: ${processingTime}ms.` : "";
      setStatusMsg(`Imagem melhorada com sucesso.${dims}${timeStr} Use o botão Download para salvar.`);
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
    setFile(null); setPreview(null); setEnhanced(null);
    setError(null); setStatusMsg(""); setFileHash(null);
    setQualityInfo(null); setProcessedWith(null);
  };

  // ── Histórico da sessão ──
  const restoreFromHistory = useCallback((entry) => {
    setFile(entry.originalFile);
    setPreview(entry.originalUrl);
    setEnhanced(entry.enhancedUrl);
    setQualityInfo(entry.qualityInfo);
    setProcessedWith(entry.processedWith);
    setMode(entry.processedWith.mode || "auto");
    setStrength(entry.processedWith.strength || "auto");
    setError(null);
    setFileHash(null);
    setStatusMsg(`Resultado restaurado: "${entry.fileName}"`);
  }, []);

  const clearHistory = useCallback(() => {
    history.forEach(entry => {
      if (entry.originalUrl !== preview) URL.revokeObjectURL(entry.originalUrl);
      if (entry.enhancedUrl !== enhanced) URL.revokeObjectURL(entry.enhancedUrl);
    });
    setHistory([]);
    setStatusMsg("Histórico da sessão limpo.");
  }, [history, preview, enhanced]);

  const uploadKeyDown = (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      inputRef.current?.click();
    }
  };

  const settingsChanged = processedWith &&
    (processedWith.mode !== mode || processedWith.strength !== strength) &&
    !(mode === "auto" || strength === "auto");

  const modeLabel = (m) => ({
    auto: "Automático", color: "Colorido", bw: "P&B",
    highcontrast: "Alto Contraste", scan: "Scan", text: "Texto/Código",
  }[m] || m);

  const strengthLabel = (s) => ({
    auto: "Automática", light: "Leve", medium: "Média", heavy: "Forte",
  }[s] || s);

  return (
    <>
      {/* Flash overlay - pelo de onça com pintas amarelas */}
      {showFlash && <div className="onca-flash" aria-hidden="true" />}

      <a className="skip-link" href="#main-content">
        Ir para conteúdo principal
      </a>

      <div className="app">
        <header className="header">
          <h1 className="sr-only">Onça Printada — Melhore seus screenshots</h1>
          <img src="/logo.png" alt="Onça Printada" className="header-logo" />
        </header>

        <main id="main-content">
          {/* ── Controls ── */}
          <div className="controls" role="group" aria-label="Configurações de processamento">
            <Tooltip id="tip-mode" text="Automático: detecta e ajusta. Colorido: mantém cores. P&B: texto limpo. Alto Contraste: acessibilidade. Texto/Código: CSV e editores. Scan: papel impresso.">
              <div className="control-group">
                <label htmlFor="select-mode">Modo</label>
                <select id="select-mode" value={mode}
                  onChange={(e) => setMode(e.target.value)} aria-describedby="tip-mode">
                  <option value="auto">Automático</option>
                  <option value="color">Colorido</option>
                  <option value="bw">Preto & Branco</option>
                  <option value="highcontrast">Alto Contraste</option>
                  <option value="text">Texto / Código</option>
                  <option value="scan">Scan de Papel</option>
                </select>
              </div>
            </Tooltip>

            {mode !== "scan" && (
              <Tooltip id="tip-strength" text="Automática: detecta a qualidade e ajusta. Leve: sutil. Média: equilibrado. Forte: máximo contraste.">
                <div className="control-group">
                  <label htmlFor="select-strength">Intensidade</label>
                  <select id="select-strength" value={strength}
                    onChange={(e) => setStrength(e.target.value)} aria-describedby="tip-strength">
                    <option value="auto">Automática</option>
                    <option value="light">Leve</option>
                    <option value="medium">Média</option>
                    <option value="heavy">Forte</option>
                  </select>
                </div>
              </Tooltip>
            )}

            {/* Checkbox auto-melhoria - discreto */}
            <Tooltip id="tip-auto" text="Quando ativo, ao colar um print (Ctrl+V) a melhoria é aplicada automaticamente, sem precisar clicar em Melhorar.">
              <label className="auto-enhance-toggle">
                <input
                  type="checkbox"
                  checked={autoEnhance}
                  onChange={(e) => setAutoEnhance(e.target.checked)}
                  aria-describedby="tip-auto"
                  aria-label="Melhoria automática ao colar"
                />
                <span className="auto-enhance-check" />
                <span className="auto-enhance-label">Auto</span>
              </label>
            </Tooltip>

            <div className="control-actions">
              <Tooltip id="tip-enhance" text="Processa a imagem com as configurações escolhidas">
                <button ref={enhanceBtnRef} className="btn btn-primary"
                  onClick={enhance} disabled={!file || loading} aria-describedby="tip-enhance">
                  {loading ? "Processando..." : settingsChanged ? "Re-processar" : "Melhorar"}
                </button>
              </Tooltip>

              {enhanced && (
                <Tooltip id="tip-download" text="Salva a imagem melhorada no seu computador como PNG">
                  <button className="btn btn-download" onClick={download} aria-describedby="tip-download">
                    Download
                  </button>
                </Tooltip>
              )}

              {file && (
                <Tooltip id="tip-clear" text="Remove a imagem atual e volta à tela inicial">
                  <button className="btn" onClick={reset} aria-describedby="tip-clear">
                    Limpar
                  </button>
                </Tooltip>
              )}
            </div>
          </div>

          {/* Quality info */}
          {qualityInfo && (
            <div className="quality-info" role="status">
              {qualityInfo.warning && (
                <span className="quality-warning">{qualityInfo.warning}</span>
              )}
              {qualityInfo.mode && (
                <span className="quality-badge">
                  {modeLabel(qualityInfo.mode)} / {strengthLabel(qualityInfo.strength)}
                </span>
              )}
              {qualityInfo.score !== undefined && (
                <span className="quality-badge" title="Score de qualidade da imagem original">
                  Qualidade: {Math.round(qualityInfo.score * 100)}%
                </span>
              )}
              {qualityInfo.scale > 1 && (
                <span className="quality-badge">Escala: {qualityInfo.scale.toFixed(1)}x</span>
              )}
              {qualityInfo.time && (
                <span className="quality-badge">{qualityInfo.time}ms</span>
              )}
            </div>
          )}

          {settingsChanged && enhanced && (
            <div className="settings-hint" role="status">
              Configurações alteradas. Clique "Re-processar" para aplicar.
            </div>
          )}

          <div aria-live="polite" aria-atomic="true" className="sr-only">{statusMsg}</div>

          {loading && (
            <div className="loading-bar" role="progressbar" aria-label="Processando imagem" aria-valuemin="0" aria-valuemax="100">
              <div className="fill" />
            </div>
          )}

          {error && <div className="status-error" role="alert">{error}</div>}

          {/* Upload zone */}
          {!file && (
            <div
              className={`upload-zone ${dragOver ? "drag-over" : ""}`}
              role="button" tabIndex={0}
              aria-label="Área de upload. Clique, arraste uma imagem ou pressione Ctrl+V para colar um print screen"
              onClick={() => inputRef.current?.click()}
              onKeyDown={uploadKeyDown}
              onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
              onDragLeave={() => setDragOver(false)}
              onDrop={handleDrop}
            >
              <input ref={inputRef} type="file" accept="image/*"
                aria-hidden="true" tabIndex={-1}
                onChange={(e) => handleFile(e.target.files[0], false)} />
              <div className="upload-content">
                <img src="/favicon.svg" alt="" className="upload-logo" />
                <p className="label">
                  <strong>Clique aqui</strong> ou arraste uma imagem
                  <br />
                  ou <span className="shortcut">Ctrl+V</span> para colar print screen
                </p>
              </div>
            </div>
          )}

          {/* Side-by-side */}
          {file && (
            <div className="compare">
              <section className="panel" role="region" aria-label="Imagem original">
                <div className="panel-header">
                  <span>Original</span>
                  <span>{formatSize(file.size)}</span>
                </div>
                <div className="panel-body">
                  <div className="img-button" role="button" tabIndex={0}
                    aria-label="Ampliar imagem original"
                    onClick={(e) => openLightbox(preview, e.currentTarget)}
                    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openLightbox(preview, e.currentTarget); } }}>
                    <img src={preview} alt="Imagem original carregada pelo usuário" />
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
                    <div className="img-button" role="button" tabIndex={0}
                      aria-label="Ampliar imagem melhorada"
                      onClick={(e) => openLightbox(enhanced, e.currentTarget)}
                      onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openLightbox(enhanced, e.currentTarget); } }}>
                      <img src={enhanced} alt="Imagem após processamento de melhoria" />
                    </div>
                  ) : (
                    <div className="placeholder">
                      {loading ? "Processando..." : 'Clique "Melhorar" ou pressione Enter'}
                    </div>
                  )}
                </div>
              </section>
            </div>
          )}

          {/* ── Histórico da sessão ── */}
          {history.length > 0 && (
            <section className="history-section" aria-labelledby="history-heading">
              <div className="history-header">
                <button
                  className="history-toggle"
                  onClick={() => setHistoryOpen(prev => !prev)}
                  aria-expanded={historyOpen}
                  aria-controls="history-list"
                >
                  <span className="history-toggle-icon" aria-hidden="true">
                    {historyOpen ? "\u25BC" : "\u25B6"}
                  </span>
                  <h2 id="history-heading">
                    Histórico da sessão ({history.length})
                  </h2>
                </button>
                <Tooltip id="tip-clear-history" text="Remove todo o histórico desta sessão">
                  <button
                    className="btn btn-clear-history"
                    onClick={clearHistory}
                    aria-describedby="tip-clear-history"
                  >
                    Limpar
                  </button>
                </Tooltip>
              </div>

              {historyOpen && (
                <ul id="history-list" className="history-list" role="list" aria-label="Resultados anteriores">
                  {history.map((entry) => (
                    <li key={entry.id} className="history-item">
                      <button
                        className="history-card"
                        onClick={() => restoreFromHistory(entry)}
                        aria-label={`Restaurar ${entry.fileName}, ${modeLabel(entry.processedWith.mode)} / ${strengthLabel(entry.processedWith.strength)}${entry.qualityInfo.score !== undefined ? `, qualidade ${Math.round(entry.qualityInfo.score * 100)}%` : ""}`}
                      >
                        <img src={entry.enhancedUrl} alt="" className="history-thumb" loading="lazy" />
                        <div className="history-meta">
                          <span className="history-filename" title={entry.fileName}>
                            {entry.fileName}
                          </span>
                          <span className="history-details">
                            {modeLabel(entry.processedWith.mode)} / {strengthLabel(entry.processedWith.strength)}
                            {entry.qualityInfo.score !== undefined && ` · ${Math.round(entry.qualityInfo.score * 100)}%`}
                          </span>
                          <time className="history-time" dateTime={new Date(entry.timestamp).toISOString()}>
                            {new Date(entry.timestamp).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
                          </time>
                        </div>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
        </main>
      </div>

      {/* Lightbox */}
      {lightbox && (
        <div className="lightbox" role="dialog" aria-modal="true"
          aria-label="Visualização ampliada da imagem"
          onClick={closeLightbox} onWheel={handleLightboxWheel}>
          <button ref={lightboxCloseRef} className="lightbox-close"
            onClick={closeLightbox} aria-label="Fechar visualização">&times;</button>

          <div className="lightbox-zoom-controls" onClick={(e) => e.stopPropagation()}>
            <button className="zoom-btn" onClick={() => setZoom((z) => Math.min(5, z + 0.5))}
              aria-label="Aumentar zoom" title="Aumentar zoom (+)">+</button>
            <span className="zoom-level">{Math.round(zoom * 100)}%</span>
            <button className="zoom-btn" onClick={() => { setZoom((z) => Math.max(0.5, z - 0.5)); if (zoom <= 1.5) setPan({ x: 0, y: 0 }); }}
              aria-label="Diminuir zoom" title="Diminuir zoom (-)">-</button>
            <button className="zoom-btn zoom-btn-text"
              onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); }}
              aria-label="Ajustar na tela" title="Ajustar na tela (0)">Ajustar</button>
          </div>

          <div className={`lightbox-content ${isPanning ? "panning" : ""} ${zoom > 1 ? "zoomed" : ""}`}
            onClick={(e) => e.stopPropagation()}
            onMouseDown={handleLightboxMouseDown} onMouseMove={handleLightboxMouseMove}
            onMouseUp={handleLightboxMouseUp} onMouseLeave={handleLightboxMouseUp}
            onDoubleClick={handleLightboxDblClick}>
            <img src={lightbox} alt="Imagem ampliada" draggable={false}
              style={{
                transform: `scale(${zoom}) translate(${pan.x / zoom}px, ${pan.y / zoom}px)`,
                transition: isPanning ? "none" : "transform 0.2s ease",
              }} />
          </div>

          <span className="lightbox-hint">
            Scroll = zoom | Duplo-clique = 250% | Arrastar = mover | Esc = fechar
          </span>
        </div>
      )}
    </>
  );
}

export default App;
