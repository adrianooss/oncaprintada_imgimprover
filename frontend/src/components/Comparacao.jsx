import { useCallback, useRef, useState } from "react";
import { useIdioma } from "../i18n/contexto.js";
import { formatSize } from "../lib/format.js";

function PainelImagem({ titulo, regiao, sufixo, children }) {
  return (
    // O nome da região é mais descritivo que o cabeçalho visível: numa lista de
    // landmarks, "Original" sozinho não diz de que se trata.
    <section className="panel" role="region" aria-label={regiao}>
      <div className="panel-header">
        <span>{titulo}</span>
        {sufixo && <span>{sufixo}</span>}
      </div>
      <div className="panel-body">{children}</div>
    </section>
  );
}

function BotaoImagem({ src, alt, rotulo, aoAmpliar }) {
  return (
    <button
      type="button" className="img-button" aria-label={rotulo}
      onClick={(e) => aoAmpliar(src, e.currentTarget)}
    >
      <img src={src} alt={alt} />
    </button>
  );
}

/**
 * Comparacao sobreposta com divisoria arrastavel.
 *
 * Lado a lado e bom para ver o enquadramento; para julgar NITIDEZ, os olhos
 * precisam dos dois no mesmo lugar da retina. E por isso que este modo existe.
 */
function Sobreposto({ original, melhorado, altOriginal, altMelhorado }) {
  const { t } = useIdioma();
  const [posicao, setPosicao] = useState(50);
  const containerRef = useRef(null);
  const arrastando = useRef(false);

  const mover = useCallback((clientX) => {
    const caixa = containerRef.current?.getBoundingClientRect();
    if (!caixa || caixa.width === 0) return;
    const pct = ((clientX - caixa.left) / caixa.width) * 100;
    setPosicao(Math.min(100, Math.max(0, pct)));
  }, []);

  const aoTeclar = (e) => {
    const passo = e.shiftKey ? 10 : 2;
    if (e.key === "ArrowLeft") { e.preventDefault(); setPosicao((p) => Math.max(0, p - passo)); }
    if (e.key === "ArrowRight") { e.preventDefault(); setPosicao((p) => Math.min(100, p + passo)); }
    if (e.key === "Home") { e.preventDefault(); setPosicao(0); }
    if (e.key === "End") { e.preventDefault(); setPosicao(100); }
  };

  return (
    <div className="compare-overlay">
      <div
        ref={containerRef}
        className="overlay-stage"
        // Arrastar começa AQUI, na imagem. Antes só começava no controle de
        // baixo, e a dica "arraste a divisória" não funcionava.
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture?.(e.pointerId);
          arrastando.current = true;
          mover(e.clientX);
        }}
        onPointerMove={(e) => arrastando.current && mover(e.clientX)}
        onPointerUp={() => { arrastando.current = false; }}
        onPointerCancel={() => { arrastando.current = false; }}
      >
        <img className="overlay-img" src={melhorado} alt={altMelhorado} draggable={false} />
        <div className="overlay-clip" style={{ width: `${posicao}%` }}>
          <img className="overlay-img overlay-img-clip" src={original}
            alt={altOriginal} draggable={false} />
        </div>
        <div className="overlay-handle" style={{ left: `${posicao}%` }} aria-hidden="true" />
      </div>

      <input
        type="range" min="0" max="100" step="1" value={Math.round(posicao)}
        className="overlay-range"
        aria-label={t("comparar.divisoria")}
        onChange={(e) => setPosicao(Number(e.target.value))}
        onKeyDown={aoTeclar}
      />
      <p className="overlay-hint">{t("comparar.dica")}</p>
    </div>
  );
}

export function Comparacao({
  arquivo, preview, melhorado, carregando, aoAmpliar, modo, setModo,
}) {
  const { t } = useIdioma();

  return (
    <>
      {melhorado && (
        <div className="compare-switch" role="group" aria-label={t("comparar.modo")}>
          {["lado", "sobreposto"].map((opcao) => (
            <button
              key={opcao}
              className={`btn btn-switch ${modo === opcao ? "is-active" : ""}`}
              aria-pressed={modo === opcao}
              onClick={() => setModo(opcao)}
            >
              {t(opcao === "lado" ? "comparar.ladoALado" : "comparar.sobreposto")}
            </button>
          ))}
        </div>
      )}

      {melhorado && modo === "sobreposto" ? (
        <Sobreposto
          original={preview} melhorado={melhorado}
          altOriginal={t("painel.altOriginal")} altMelhorado={t("painel.altMelhorado")}
        />
      ) : (
        <div className="compare">
          <PainelImagem
            titulo={t("painel.original")} regiao={t("painel.regiaoOriginal")}
            sufixo={formatSize(arquivo.size)}
          >
            <BotaoImagem
              src={preview} alt={t("painel.altOriginal")}
              rotulo={t("painel.ampliarOriginal")} aoAmpliar={aoAmpliar}
            />
          </PainelImagem>

          <PainelImagem
            titulo={t("painel.melhorado")} regiao={t("painel.regiaoMelhorado")}
            sufixo={melhorado ? "PNG" : null}
          >
            {melhorado ? (
              <BotaoImagem
                src={melhorado} alt={t("painel.altMelhorado")}
                rotulo={t("painel.ampliarMelhorado")} aoAmpliar={aoAmpliar}
              />
            ) : (
              <div className="placeholder">
                {carregando ? t("acao.processando") : t("painel.vazio")}
              </div>
            )}
          </PainelImagem>
        </div>
      )}
    </>
  );
}
