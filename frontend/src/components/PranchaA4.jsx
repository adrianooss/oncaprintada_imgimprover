import { useIdioma } from "../i18n/contexto.js";
import { useRotulos } from "../hooks/useRotulos.js";

/**
 * Prancha A4 para impressão ou PDF.
 *
 * É aqui que o app deixa de entregar imagem e passa a entregar documento. Cada
 * página traz um resultado com a legenda que sustenta a prova: de que arquivo
 * veio, quando foi processado, com quais parâmetros e por qual versão do
 * pipeline.
 *
 * A geração do PDF é do navegador (Ctrl+P → Salvar como PDF). Não embutimos
 * biblioteca de PDF de propósito: ela rasterizaria a imagem de novo, e
 * recodificar uma prova é exatamente o que R1 evita. O caminho de impressão
 * do navegador entrega o PNG original ao renderizador.
 */

/**
 * Escolhe a orientação da folha pela forma da imagem.
 *
 * Balancete de ERP costuma ser faixa larga e baixa (1500×243). Numa folha em
 * retrato ele ocupa menos de um terço da área útil — o resto é papel gasto e
 * texto menor do que precisaria ser. O ponto de virada é a imagem ficar mais
 * larga que alta: daí em diante a paisagem aproveita mais área.
 */
function orientacaoDe(meta) {
  const l = meta?.largura;
  const a = meta?.altura;
  if (!l || !a) return "retrato";
  return l / a > 1.02 ? "paisagem" : "retrato";
}

export function PranchaA4({ itens, aoFechar, hashCurto = 12 }) {
  const { t, idioma } = useIdioma();
  const rotulo = useRotulos();

  const dataHora = (ts) =>
    new Date(ts).toLocaleString(idioma, {
      day: "2-digit", month: "2-digit", year: "numeric",
      hour: "2-digit", minute: "2-digit",
    });

  return (
    <section className="prancha" aria-labelledby="prancha-heading">
      <div className="prancha-barra no-imprimir">
        <h2 id="prancha-heading" className="prancha-heading">
          {t("prancha.titulo", { total: itens.length })}
        </h2>
        <div className="prancha-acoes">
          <button className="btn btn-primary" onClick={() => window.print()}>
            {t("prancha.imprimir")}
          </button>
          <button className="btn" onClick={aoFechar}>{t("prancha.voltar")}</button>
        </div>
      </div>

      <p className="prancha-dica no-imprimir">{t("prancha.dica")}</p>

      <div className="prancha-folhas">
        {itens.map((item, i) => {
          const hash = item.meta?.sha256 ?? null;
          const orientacao = orientacaoDe(item.meta);
          return (
            <article className={`folha folha-${orientacao}`} key={item.id}>
              <header className="folha-topo">
                <span className="folha-arquivo" title={item.nome}>{item.nome}</span>
                <span className="folha-paginacao">
                  {t("prancha.pagina", { n: i + 1, total: itens.length })}
                </span>
              </header>

              <div className="folha-imagem">
                <img src={item.url} alt={t("prancha.alt", { arquivo: item.nome })} />
              </div>

              <footer className="folha-legenda">
                <dl>
                  <div>
                    <dt>{t("prancha.processadoEm")}</dt>
                    <dd>{dataHora(item.processadoEm)}</dd>
                  </div>
                  <div>
                    <dt>{t("prancha.tratamento")}</dt>
                    <dd>
                      {rotulo.modo(item.meta?.mode)} / {rotulo.intensidade(item.meta?.strength)}
                      {item.meta?.scale > 1 && ` · ${item.meta.scale.toFixed(1)}×`}
                    </dd>
                  </div>
                  <div>
                    <dt>{t("prancha.origem")}</dt>
                    <dd className="mono">
                      {hash
                        ? `SHA-256 ${hash.slice(0, hashCurto)}…`
                        : t("prancha.origemIndisponivel")}
                    </dd>
                  </div>
                  <div>
                    <dt>{t("prancha.pipeline")}</dt>
                    <dd className="mono">{item.meta?.versao ?? "—"}</dd>
                  </div>
                </dl>
                <p className="folha-declaracao">{t("prancha.declaracao")}</p>
              </footer>
            </article>
          );
        })}
      </div>
    </section>
  );
}
