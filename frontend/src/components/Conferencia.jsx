import { useIdioma } from "../i18n/contexto.js";

/**
 * Conferência de leitura.
 *
 * Não é transcrição: é alerta. A pergunta que responde é "alguém vai conseguir
 * ler este número no meu parecer?", e a resposta útil é o retângulo em cima do
 * trecho duvidoso — porque o único conserto real para texto pequeno demais é
 * refazer a captura na origem, e só o humano pode fazer isso.
 */

function faixaDeConfianca(media) {
  if (media >= 85) return "boa";
  if (media >= 70) return "atencao";
  return "ruim";
}

export function Conferencia({ resultado, imagemUrl, carregando, erro, aoFechar }) {
  const { t } = useIdioma();

  if (carregando) {
    return (
      <section className="conferencia" aria-live="polite">
        <p className="conferencia-carregando">{t("conferencia.lendo")}</p>
      </section>
    );
  }

  if (erro) {
    return (
      <section className="conferencia">
        <p className="status-error" role="alert">{erro}</p>
        <button className="btn" onClick={aoFechar}>{t("conferencia.fechar")}</button>
      </section>
    );
  }

  if (!resultado) return null;

  // Zero trechos lidos não é "nenhum trecho duvidoso". Dizer que está tudo bem
  // sem ter lido um número é o pior erro que esta tela pode cometer.
  if (resultado.total_palavras === 0) {
    return (
      <section className="conferencia">
        <p className="conferencia-resumo conferencia-ruim" role="alert">
          {t("conferencia.nadaLido")}
        </p>
        <button className="btn" onClick={aoFechar}>{t("conferencia.fechar")}</button>
      </section>
    );
  }

  const { confianca_media: media, total_palavras: total, suspeitas,
          total_suspeitas: totalSuspeitas, suspeitas_numericas: numericas,
          largura, altura } = resultado;
  const faixa = faixaDeConfianca(media);

  return (
    <section className="conferencia" aria-labelledby="conferencia-heading">
      <div className="conferencia-topo">
        <h2 id="conferencia-heading" className="conferencia-heading">
          {t("conferencia.titulo")}
        </h2>
        <button className="btn" onClick={aoFechar}>{t("conferencia.fechar")}</button>
      </div>

      <p className={`conferencia-resumo conferencia-${faixa}`} role="status">
        {totalSuspeitas === 0
          ? t("conferencia.tudoLegivel", { media, total })
          : t("conferencia.temSuspeitas", { total: totalSuspeitas, media })}
      </p>

      {numericas > 0 && (
        <p className="conferencia-alerta" role="alert">
          {t("conferencia.numerosDuvidosos", { total: numericas })}
        </p>
      )}

      {totalSuspeitas > 0 && (
        <>
          {/* Os retângulos vivem num overlay em coordenadas percentuais: a
              imagem é redimensionada pelo CSS e as caixas acompanham. */}
          <div className="conferencia-mapa">
            <img src={imagemUrl} alt={t("conferencia.altMapa")} />
            <div className="conferencia-marcas" aria-hidden="true">
              {suspeitas.map((p, i) => (
                <span
                  key={`${p.texto}-${i}`}
                  className={`marca ${p.numerico ? "marca-numero" : ""}`}
                  style={{
                    left: `${(p.caixa.x / largura) * 100}%`,
                    top: `${(p.caixa.y / altura) * 100}%`,
                    width: `${(p.caixa.largura / largura) * 100}%`,
                    height: `${(p.caixa.altura / altura) * 100}%`,
                  }}
                />
              ))}
            </div>
          </div>

          <ol className="conferencia-lista">
            {suspeitas.map((p, i) => (
              <li key={`${p.texto}-${i}-item`} className={p.numerico ? "e-numero" : ""}>
                <span className="conferencia-texto">{p.texto}</span>
                <span className="conferencia-conf">{Math.round(p.confianca)}%</span>
              </li>
            ))}
          </ol>
        </>
      )}

      <p className="conferencia-nota">{t("conferencia.nota")}</p>
    </section>
  );
}
