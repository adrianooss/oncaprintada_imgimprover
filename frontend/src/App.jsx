import { useCallback, useEffect, useRef, useState } from "react";
import "./App.css";

import { useIdioma } from "./i18n/contexto.js";
import { useOwnedObjectUrl } from "./hooks/useOwnedObjectUrl.js";
import { useHistorico } from "./hooks/useHistorico.js";
import { useMensagemDeErro } from "./hooks/useMensagemDeErro.js";
import { useConferencia } from "./hooks/useConferencia.js";
import { useLote, LOTE_MAX } from "./hooks/useLote.js";
import { usePrefereMenosMovimento } from "./hooks/usePrefereMenosMovimento.js";
import { melhorarImagem } from "./lib/api.js";
import { baseName, nomeDoColado } from "./lib/format.js";

import { Controles } from "./components/Controles.jsx";
import { InfoQualidade } from "./components/InfoQualidade.jsx";
import { ZonaUpload } from "./components/ZonaUpload.jsx";
import { Comparacao } from "./components/Comparacao.jsx";
import { Historico } from "./components/Historico.jsx";
import { Lote } from "./components/Lote.jsx";
import { PranchaA4 } from "./components/PranchaA4.jsx";
import { Conferencia } from "./components/Conferencia.jsx";
import { Lightbox } from "./components/Lightbox.jsx";

// Copiar imagem só existe em contexto seguro (https ou localhost). Servido por
// http na rede local, o botão não aparece em vez de aparecer e falhar.
const PODE_COPIAR =
  typeof ClipboardItem !== "undefined" && !!globalThis.navigator?.clipboard?.write;

function App() {
  const { t } = useIdioma();
  const menosMovimento = usePrefereMenosMovimento();

  const [file, setFile] = useState(null);
  const [preview, setPreviewFrom] = useOwnedObjectUrl();
  const [enhanced, setEnhancedFrom] = useOwnedObjectUrl();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [statusMsg, setStatusMsg] = useState("");
  const [mode, setMode] = useState("auto");
  const [strength, setStrength] = useState("auto");
  const [dragOver, setDragOver] = useState(false);
  const [lightbox, setLightbox] = useState(null);
  const [fileHash, setFileHash] = useState(null);
  const [qualityInfo, setQualityInfo] = useState(null);
  const [requestedWith, setRequestedWith] = useState(null);
  const [autoEnhance, setAutoEnhance] = useState(false);
  const [showFlash, setShowFlash] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(true);
  const [compareMode, setCompareMode] = useState("lado");
  const [prancha, setPrancha] = useState(false);
  const [copiado, setCopiado] = useState(false);
  const copiadoTimer = useRef(null);
  useEffect(() => () => clearTimeout(copiadoTimer.current), []);

  const { historico, registrar, limpar } = useHistorico();

  const mensagemDeErro = useMensagemDeErro();
  const lote = useLote({ mode, strength, mensagemDeErro });
  const conferencia = useConferencia();
  // Com uma imagem aberta, o lote espera atrás dela em vez de escondê-la: colar
  // um print no meio de um lote não mostrava nada.
  const emLote = lote.itens.length > 0 && !file;

  const inputRef = useRef();
  const enhanceBtnRef = useRef();
  const lightboxTriggerRef = useRef(null);
  const pendingAutoEnhance = useRef(false);
  const enhanceRef = useRef(null);
  const flashTimer = useRef(null);
  const enhancedBlob = useRef(null);
  const soltarRef = useRef(null);

  // Quem está em andamento. Trocar de imagem no meio do processamento mostrava
  // o resultado de A com o nome de B; agora a resposta atrasada é descartada.
  const tarefa = useRef(null);
  const abandonar = useCallback(() => {
    tarefa.current?.abort();
    tarefa.current = null;
    setLoading(false);
  }, []);
  useEffect(() => () => tarefa.current?.abort(), []);

  const fecharConferencia = conferencia.fechar;

  const triggerFlash = useCallback(() => {
    // Efeito de tela cheia com alto contraste: quem pediu menos movimento no
    // sistema não vê. (WCAG 2.3.3)
    if (menosMovimento) return;
    // O timer é guardado e cancelado: sem isso, sair da página no meio do
    // flash deixa um temporizador vivo mexendo em componente desmontado.
    clearTimeout(flashTimer.current);
    setShowFlash(true);
    flashTimer.current = setTimeout(() => setShowFlash(false), 800);
  }, [menosMovimento]);

  useEffect(() => () => clearTimeout(flashTimer.current), []);

  const handleFile = useCallback(
    (f, fromPaste = false) => {
      if (!f) return;
      if (!f.type.startsWith("image/")) {
        setError(t("erro.tipoInvalido"));
        return;
      }

      abandonar();
      fecharConferencia();
      setFile(f);
      setPreviewFrom(f);
      setEnhancedFrom(null);
      setError(null);
      setFileHash(null);
      setQualityInfo(null);
      setRequestedWith(null);
      setCompareMode("lado");

      if (autoEnhance && fromPaste) {
        pendingAutoEnhance.current = true;
        setStatusMsg(t("status.coladaAuto"));
      } else {
        setStatusMsg(t("status.carregada", { arquivo: f.name }));
      }
    },
    [autoEnhance, setPreviewFrom, setEnhancedFrom, t, abandonar, fecharConferencia]
  );

  const reset = () => {
    abandonar();
    fecharConferencia();
    setFile(null);
    setPreviewFrom(null);
    setEnhancedFrom(null);
    setError(null);
    setStatusMsg("");
    setFileHash(null);
    setQualityInfo(null);
    setRequestedWith(null);
    setCompareMode("lado");
  };

  /**
   * Ponto de entrada de arquivos. Um arquivo segue o caminho de 4 segundos;
   * varios entram na fila de lote, que e o caso real de fechar um relatorio.
   */
  const handleFiles = (lista, fromPaste = false) => {
    const arquivos = Array.from(lista ?? []);
    if (arquivos.length === 0) return;
    if (arquivos.length === 1) {
      handleFile(arquivos[0], fromPaste);
      return;
    }
    const imagens = arquivos.filter((f) => f.type.startsWith("image/"));
    if (imagens.length === 0) {
      setError(t("erro.tipoInvalido"));
      return;
    }
    reset();
    setPrancha(false);
    const aceitos = lote.carregar(imagens);
    setStatusMsg(
      aceitos < imagens.length ? t("lote.limite", { total: LOTE_MAX }) : ""
    );
  };

  // Soltar um arquivo fora da área tracejada fazia o navegador ABRIR o arquivo
  // no lugar do app, e a sessão inteira ia junto. A janela toda recebe.
  useEffect(() => {
    soltarRef.current = handleFiles;
  });
  useEffect(() => {
    const permitir = (e) => e.preventDefault();
    const soltar = (e) => {
      if (e.defaultPrevented) return; // a área de upload já tratou
      e.preventDefault();
      soltarRef.current?.(e.dataTransfer?.files, false);
    };
    window.addEventListener("dragover", permitir);
    window.addEventListener("drop", soltar);
    return () => {
      window.removeEventListener("dragover", permitir);
      window.removeEventListener("drop", soltar);
    };
  }, []);

  useEffect(() => {
    if (!file) return;
    if (pendingAutoEnhance.current) {
      pendingAutoEnhance.current = false;
      const id = setTimeout(() => enhanceRef.current?.(), 100);
      return () => clearTimeout(id);
    }
    enhanceBtnRef.current?.focus();
  }, [file]);

  useEffect(() => {
    const aoColar = (e) => {
      const itens = e.clipboardData?.items;
      if (!itens) return;
      for (const item of itens) {
        if (item.type.startsWith("image/")) {
          e.preventDefault();
          const blob = item.getAsFile();
          handleFile(new File([blob], nomeDoColado(item.type), { type: item.type }), true);
          break;
        }
      }
    };
    window.addEventListener("paste", aoColar);
    return () => window.removeEventListener("paste", aoColar);
  }, [handleFile]);

  const enhance = async () => {
    if (!file) return;
    abandonar();
    fecharConferencia();
    const esta = new AbortController();
    tarefa.current = esta;
    triggerFlash();
    setLoading(true);
    setError(null);
    setEnhancedFrom(null);
    setStatusMsg(t("status.processando"));

    try {
      const { blob, meta } = await melhorarImagem({
        file, fileHash, mode, strength, signal: esta.signal,
      });
      if (tarefa.current !== esta) return; // já é de outra imagem

      if (meta.hash) setFileHash(meta.hash);
      setEnhancedFrom(blob);
      enhancedBlob.current = blob;
      setQualityInfo(meta);

      const pedido = { mode, strength };
      setRequestedWith(pedido);

      registrar({
        fileName: file.name,
        originalFile: file,
        enhancedBlob: blob,
        qualityInfo: { ...meta },
        processedWith: { mode: meta.mode, strength: meta.strength },
        requestedWith: pedido,
      });

      setStatusMsg(
        t("status.sucesso", { largura: meta.largura, altura: meta.altura, ms: meta.time })
      );
    } catch (err) {
      if (tarefa.current !== esta) return;
      setError(mensagemDeErro(err));
      setStatusMsg("");
    } finally {
      if (tarefa.current === esta) {
        tarefa.current = null;
        setLoading(false);
      }
    }
  };
  useEffect(() => {
    enhanceRef.current = enhance;
  });

  const download = () => {
    if (!enhanced) return;
    const a = document.createElement("a");
    a.href = enhanced;
    a.download = `oncaprintada_${baseName(file?.name)}.png`;
    a.click();
  };

  const copiar = async () => {
    try {
      await navigator.clipboard.write([
        new ClipboardItem({ "image/png": enhancedBlob.current }),
      ]);
      setError(null);
      setStatusMsg(t("status.copiada"));
      setCopiado(true);
      clearTimeout(copiadoTimer.current);
      copiadoTimer.current = setTimeout(() => setCopiado(false), 2000);
    } catch {
      setCopiado(false);
      setError(t("erro.copiar"));
    }
  };

  const restaurar = useCallback(
    (entrada) => {
      abandonar();
      fecharConferencia();
      // URLs novas: as da entrada continuam pertencendo a ela. (R6)
      setFile(entrada.originalFile);
      setPreviewFrom(entrada.originalFile);
      setEnhancedFrom(entrada.enhancedBlob);
      enhancedBlob.current = entrada.enhancedBlob;
      setQualityInfo(entrada.qualityInfo);
      setRequestedWith(entrada.requestedWith);
      // Volta o que o usuário havia escolhido, não o que o auto resolveu.
      setMode(entrada.requestedWith?.mode ?? entrada.processedWith.mode ?? "auto");
      setStrength(entrada.requestedWith?.strength ?? entrada.processedWith.strength ?? "auto");
      setError(null);
      // O hash é daquele arquivo: com ele, conferir e reprocessar continuam
      // valendo. Se já saiu do cache, o servidor pede o arquivo de novo.
      setFileHash(entrada.qualityInfo.hash ?? null);
      setStatusMsg(t("status.restaurado", { arquivo: entrada.fileName }));
    },
    [setPreviewFrom, setEnhancedFrom, t, abandonar, fecharConferencia]
  );

  const limparHistorico = useCallback(() => {
    limpar();
    setStatusMsg(t("status.historicoLimpo"));
  }, [limpar, t]);

  const abrirLightbox = useCallback((url, gatilho) => {
    lightboxTriggerRef.current = gatilho;
    setLightbox(url);
  }, []);

  const fecharLightbox = useCallback(() => {
    setLightbox(null);
    // O painel que abriu nunca sai da árvore, então o nó guardado continua
    // vivo e pode receber o foco direto.
    lightboxTriggerRef.current?.focus();
  }, []);

  // Compara o que foi PEDIDO na última execução com o que está selecionado
  // agora. Comparar contra o resultado resolvido fazia "auto" parecer sempre
  // igual, e trocar o modo com intensidade em auto não acendia o aviso.
  const settingsChanged =
    !!requestedWith &&
    (requestedWith.mode !== mode || requestedWith.strength !== strength);

  return (
    <>
      {showFlash && <div className="onca-flash" aria-hidden="true" />}

      <a className="skip-link" href="#main-content">
        {t("app.pularParaConteudo")}
      </a>

      <div className="app">
        <header className="header">
          <h1 className="sr-only">{t("app.subtitulo")}</h1>
          <img src="/logo.png" alt={t("app.titulo")} className="header-logo"
            width="340" height="176" fetchPriority="high" />
        </header>

        <main id="main-content">
          <Controles
            mode={mode} setMode={setMode}
            strength={strength} setStrength={setStrength}
            autoEnhance={autoEnhance} setAutoEnhance={setAutoEnhance}
            onMelhorar={enhance} onDownload={download} onLimpar={reset}
            onCopiar={PODE_COPIAR ? copiar : null} copiado={copiado}
            // Com o modo que gerou o que está na tela, não com o do seletor:
            // senão a conferência fala de uma imagem que ninguém está vendo.
            onConferir={
              fileHash && requestedWith
                ? () => conferencia.conferir({ fileHash, ...requestedWith })
                : null
            }
            temArquivo={!!file} temResultado={!!enhanced}
            carregando={loading} configAlterada={settingsChanged}
            botaoRef={enhanceBtnRef}
          />

          <InfoQualidade info={qualityInfo} />

          {settingsChanged && enhanced && (
            <div className="settings-hint" role="status">{t("config.alterada")}</div>
          )}

          <div aria-live="polite" aria-atomic="true" className="sr-only">{statusMsg}</div>

          {/* Sem aria-valuenow: a barra é indeterminada, e declarar min/max sem
              valor faz o leitor anunciar "0 por cento" o tempo todo. */}
          {loading && (
            <div className="loading-bar" role="progressbar" aria-label={t("progresso.rotulo")}>
              <div className="fill" />
            </div>
          )}

          {error && <div className="status-error" role="alert">{error}</div>}

          {!file && !emLote && (
            <ZonaUpload
              inputRef={inputRef} aoEscolher={handleFiles}
              arrastando={dragOver} setArrastando={setDragOver}
              aoSoltar={(e) => {
                e.preventDefault();
                setDragOver(false);
                handleFiles(e.dataTransfer.files, false);
              }}
            />
          )}

          {emLote && prancha && (
            <PranchaA4 itens={lote.prontos} aoFechar={() => setPrancha(false)} />
          )}

          {emLote && !prancha && (
            <Lote
              lote={lote} aoAmpliar={abrirLightbox}
              aoSair={() => { setPrancha(false); lote.limpar(); }}
              aoMontarPrancha={() => setPrancha(true)}
            />
          )}

          {file && (
            <Comparacao
              arquivo={file} preview={preview} melhorado={enhanced}
              carregando={loading} aoAmpliar={abrirLightbox}
              modo={compareMode} setModo={setCompareMode}
            />
          )}

          {conferencia.aberta && enhanced && (
            <Conferencia
              resultado={conferencia.resultado}
              imagemUrl={enhanced}
              carregando={conferencia.carregando}
              erro={conferencia.erro}
              aoFechar={conferencia.fechar}
            />
          )}

          {enhanced && (
            <p className="rodape-nota">
              {t("proveniencia.aviso")} {t("privacidade.aviso")}
            </p>
          )}

          <Historico
            entradas={historico} aberto={historyOpen} setAberto={setHistoryOpen}
            aoRestaurar={restaurar} aoLimpar={limparHistorico}
          />
        </main>
      </div>

      {lightbox && <Lightbox src={lightbox} aoFechar={fecharLightbox} />}
    </>
  );
}

export default App;
