import { useCallback, useEffect, useRef, useState } from "react";
import { useIdioma } from "../i18n/contexto.js";

const ZOOM_MIN = 0.5;
const ZOOM_MAX = 5;

export function Lightbox({ src, aoFechar }) {
  const { t } = useIdioma();
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [arrastando, setArrastando] = useState(false);

  const raizRef = useRef(null);
  const fecharRef = useRef(null);
  const inicioArrasto = useRef({ x: 0, y: 0 });
  const panInicial = useRef({ x: 0, y: 0 });

  const ajustar = useCallback(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }, []);

  const aplicarZoom = useCallback((delta) => {
    setZoom((z) => {
      const proximo = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, z + delta));
      if (proximo <= 1) setPan({ x: 0, y: 0 });
      return proximo;
    });
  }, []);

  // Foco inicial e atalhos. Sem requestAnimationFrame: o ref ja esta anexado
  // quando o efeito roda, e em aba de segundo plano o rAF nao dispara. (R10)
  useEffect(() => {
    fecharRef.current?.focus();

    const aoTeclar = (e) => {
      if (e.key === "Escape") aoFechar();
      if (e.key === "+" || e.key === "=") aplicarZoom(0.5);
      if (e.key === "-") aplicarZoom(-0.5);
      if (e.key === "0") ajustar();
      if (e.key === "Tab") {
        const foco = raizRef.current?.querySelectorAll("button");
        const lista = Array.from(foco ?? []);
        if (!lista.length) return;
        e.preventDefault();
        const i = lista.indexOf(document.activeElement);
        const proximo = e.shiftKey
          ? lista[i <= 0 ? lista.length - 1 : i - 1]
          : lista[i >= lista.length - 1 ? 0 : i + 1];
        proximo.focus();
      }
    };
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  }, [aoFechar, aplicarZoom, ajustar]);

  // O React registra `wheel` como listener passivo, entao um onWheel com
  // preventDefault nao impede a pagina de rolar atras do dialogo.
  useEffect(() => {
    const el = raizRef.current;
    if (!el) return;
    const aoRolar = (e) => {
      e.preventDefault();
      aplicarZoom(e.deltaY > 0 ? -0.3 : 0.3);
    };
    el.addEventListener("wheel", aoRolar, { passive: false });
    return () => el.removeEventListener("wheel", aoRolar);
  }, [aplicarZoom]);

  return (
    <div
      ref={raizRef} className="lightbox" role="dialog" aria-modal="true"
      aria-label={t("lightbox.dialogo")}
      onClick={aoFechar}
    >
      <button ref={fecharRef} className="lightbox-close"
        onClick={aoFechar} aria-label={t("lightbox.fechar")}>
        &times;
      </button>

      <div className="lightbox-zoom-controls" onClick={(e) => e.stopPropagation()}>
        <button className="zoom-btn" onClick={() => aplicarZoom(0.5)}
          aria-label={t("lightbox.mais")} title={`${t("lightbox.mais")} (+)`}>+</button>
        <span className="zoom-level">{Math.round(zoom * 100)}%</span>
        <button className="zoom-btn" onClick={() => aplicarZoom(-0.5)}
          aria-label={t("lightbox.menos")} title={`${t("lightbox.menos")} (-)`}>-</button>
        <button className="zoom-btn zoom-btn-text" onClick={ajustar}
          aria-label={t("lightbox.ajustar")} title={`${t("lightbox.ajustar")} (0)`}>
          {t("lightbox.ajustarCurto")}
        </button>
      </div>

      <div
        className={`lightbox-content ${arrastando ? "panning" : ""} ${zoom > 1 ? "zoomed" : ""}`}
        onClick={(e) => e.stopPropagation()}
        onMouseDown={(e) => {
          if (zoom <= 1) return;
          e.preventDefault();
          setArrastando(true);
          inicioArrasto.current = { x: e.clientX, y: e.clientY };
          panInicial.current = { ...pan };
        }}
        onMouseMove={(e) => {
          if (!arrastando) return;
          setPan({
            x: panInicial.current.x + (e.clientX - inicioArrasto.current.x),
            y: panInicial.current.y + (e.clientY - inicioArrasto.current.y),
          });
        }}
        onMouseUp={() => setArrastando(false)}
        onMouseLeave={() => setArrastando(false)}
        onDoubleClick={(e) => {
          e.stopPropagation();
          if (zoom > 1) ajustar();
          else setZoom(2.5);
        }}
      >
        <img
          src={src} alt={t("lightbox.alt")} draggable={false}
          style={{
            transform: `scale(${zoom}) translate(${pan.x / zoom}px, ${pan.y / zoom}px)`,
            transition: arrastando ? "none" : "transform 0.2s ease",
          }}
        />
      </div>

      <span className="lightbox-hint">{t("lightbox.dica")}</span>
    </div>
  );
}
