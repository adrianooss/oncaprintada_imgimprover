from fastapi import APIRouter, FastAPI, File, Request, UploadFile, Query, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from enum import Enum
from contextlib import contextmanager
from functools import lru_cache
import cv2
import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo

try:
    import pytesseract
except ImportError:  # pragma: no cover - o wrapper vem em requirements.txt
    pytesseract = None
import collections
import io
import hashlib
import json
import logging
import os
import re
import secrets
import threading
import time
import tempfile
from datetime import datetime, timezone

import imagem
from imagem import analyze_input_quality, detect_mode, estimar_inclinacao  # noqa: F401

# Versão do pipeline. Entra na proveniência de cada resultado: sem ela, o
# processamento não é reproduzível anos depois, e prova irreproduzível vale
# menos. Suba a cada mudança que altere o resultado percebido.
PIPELINE_VERSION = "3.0.0"

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
MAX_INPUT_PIXELS = 40_000_000  # 40 MP -- barreira contra decompression bomb
FORMATOS = ["PNG", "JPEG", "WEBP", "BMP", "TIFF"]
ALLOWED_TYPES = {"image/png", "image/jpeg", "image/webp", "image/bmp", "image/tiff"}

# Um PNG de 200 KB pode declarar 30000x30000 no cabecalho. Sem este limite, o
# decode aloca gigabytes antes de qualquer checagem nossa.
Image.MAX_IMAGE_PIXELS = MAX_INPUT_PIXELS

# Cache directory for re-processing without re-upload (Melhoria 5)
CACHE_DIR = os.path.join(tempfile.gettempdir(), "oncaprintada_cache")
CACHE_TTL = 30 * 60  # 30 minutes
os.makedirs(CACHE_DIR, mode=0o700, exist_ok=True)

# O hash vem do cliente na rota /enhance-cached. Sem esta forma exata, um
# file_hash com ".." vira caminho arbitrario dentro de cache_load/cache_store.
HASH_RE = re.compile(r"^[0-9a-f]{16}$")

# Em producao o frontend fala com o backend pelo proxy /api do nginx (mesma
# origem, sem CORS). A lista abaixo cobre o desenvolvimento; ALLOWED_ORIGINS
# sobrescreve, e "*" reabre para todos quando for mesmo essa a intencao.
_origins_env = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:3000,http://127.0.0.1:3000",
)
ALLOWED_ORIGINS = (
    ["*"] if _origins_env.strip() == "*"
    else [o.strip() for o in _origins_env.split(",") if o.strip()]
)

# Quantos pipelines podem rodar ao mesmo tempo. Cada um segura várias cópias
# da matriz; sem teto, N uploads simultâneos derrubam o processo por memória.
MAX_CONCURRENT = int(os.getenv("MAX_CONCURRENT", "4"))
_pipeline_slots = threading.BoundedSemaphore(MAX_CONCURRENT)

# Cota do cache em disco. Sem isto, meia hora de uso intenso enche o volume.
CACHE_MAX_BYTES = int(os.getenv("CACHE_MAX_BYTES", str(512 * 1024 * 1024)))

# Limite de taxa por IP: a API é CPU cara e anônima.
# 120 cobre um lote cheio (50) mais a conferência; quem segura CPU é o semáforo.
RATE_LIMIT = int(os.getenv("RATE_LIMIT", "120"))      # requisições
RATE_WINDOW = int(os.getenv("RATE_WINDOW", "60"))     # segundos
_rate_hits: dict[str, collections.deque] = collections.defaultdict(collections.deque)
_rate_lock = threading.Lock()

# Atrás do nginx, `request.client.host` é sempre o nginx: o limite "por IP" era
# um só para todo mundo. Com isto ligado, vale o X-Real-IP que o NOSSO nginx
# escreve. Só ligue quando houver um proxy na frente -- sem ele, o cabeçalho vem
# do cliente e qualquer um o forja.
CONFIAR_NO_PROXY = os.getenv("CONFIAR_NO_PROXY", "0") == "1"

OCR_TEMPO_MAX = int(os.getenv("OCR_TEMPO_MAX", "45"))  # segundos

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(message)s")
log = logging.getLogger("onca")


def log_event(event: str, **campos):
    """
    Log em uma linha de JSON. Nunca registra conteúdo de imagem nem nome de
    arquivo -- o print é dado pessoal (R16); só metadado agregável entra.
    """
    log.info(json.dumps({"evento": event, "ts": time.time(), **campos},
                        ensure_ascii=False))


app = FastAPI(title="Onça Printada API", version=PIPELINE_VERSION)


def ip_do_cliente(request: Request) -> str:
    if CONFIAR_NO_PROXY and request.headers.get("x-real-ip"):
        return request.headers["x-real-ip"]
    return request.client.host if request.client else "desconhecido"


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    if request.method == "POST":
        ip = ip_do_cliente(request)
        agora = time.monotonic()
        with _rate_lock:
            marcas = _rate_hits[ip]
            while marcas and agora - marcas[0] > RATE_WINDOW:
                marcas.popleft()
            if len(marcas) >= RATE_LIMIT:
                espera = int(RATE_WINDOW - (agora - marcas[0])) + 1
                log_event("rate_limit", ip_hash=hashlib.sha256(ip.encode()).hexdigest()[:8])
                return JSONResponse(
                    status_code=429,
                    content={"detail": {
                        "codigo": "limite_de_taxa",
                        "mensagem": f"Muitas requisições. Tente de novo em {espera}s.",
                        "dados": {"segundos": espera},
                    }},
                    headers={"Retry-After": str(espera)},
                )
            marcas.append(agora)
            # Não deixa o dicionário crescer para sempre com IPs de uma visita.
            # Olha a última marca, não se a fila está vazia: a fila só esvazia
            # quando o mesmo IP volta, então quem veio uma vez ficava para sempre.
            if len(_rate_hits) > 10_000:
                for chave in [k for k, v in _rate_hits.items()
                              if not v or agora - v[-1] > RATE_WINDOW]:
                    del _rate_hits[chave]
    resposta = await call_next(request)
    # O corpo é um balancete: nenhum proxy ou navegador deve guardar cópia.
    resposta.headers.setdefault("Cache-Control", "no-store")
    return resposta


app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def erro(status: int, codigo: str, mensagem: str, **dados) -> HTTPException:
    """
    Erro com código legível por máquina.

    A interface tem três idiomas; a mensagem em português serve para quem chama
    a API direto (curl, script), e o `codigo` é o que o frontend traduz. Sem
    ele, um usuário em espanhol receberia o erro em português — que foi
    exatamente o que a primeira versão da i18n deixou passar.
    """
    corpo = {"codigo": codigo, "mensagem": mensagem}
    if dados:
        corpo["dados"] = dados
    return HTTPException(status_code=status, detail=corpo)


@contextmanager
def vaga():
    """
    Uma das MAX_CONCURRENT vagas de CPU. Abrange decodificar, processar e OCR:
    antes só o processamento contava, e dezenas de decodes de 40 MP simultâneos
    derrubavam o processo por memória.
    """
    if not _pipeline_slots.acquire(timeout=30):
        raise erro(503, "servidor_ocupado",
                   "Servidor ocupado processando outras imagens. Tente em instantes.")
    try:
        yield
    finally:
        _pipeline_slots.release()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def guard_input_size(image_bytes: bytes) -> tuple[int, int]:
    """
    Le apenas o cabecalho da imagem (Pillow e preguicoso) para recusar
    dimensoes absurdas ANTES do decode alocar a matriz inteira.
    """
    limite = MAX_INPUT_PIXELS // 1_000_000
    try:
        # Lista fechada: a Pillow abre dezenas de formatos exóticos, e cada
        # leitor a mais é superfície de ataque para bytes de desconhecido.
        with Image.open(io.BytesIO(image_bytes), formats=FORMATOS) as probe:
            w, h = probe.size
    except Image.DecompressionBombError:
        # A propria Pillow barrou antes de nos: dimensoes absurdas no cabecalho.
        raise erro(
            413, "imagem_grande_demais",
            f"Imagem grande demais. O limite é {limite} MP. "
            f"Recorte a área que interessa e envie de novo.",
            limite_mp=limite,
        )
    except Exception:
        raise erro(
            422, "formato_nao_reconhecido",
            "Formato de imagem não reconhecido. Use PNG, JPEG, WebP ou BMP.",
        )
    if w * h > MAX_INPUT_PIXELS:
        raise erro(
            413, "imagem_grande_demais",
            f"Imagem grande demais ({w}×{h} = {w * h / 1e6:.1f} MP). "
            f"O limite é {limite} MP. "
            f"Recorte a área que interessa e envie de novo.",
            limite_mp=limite, largura=w, altura=h,
        )
    return w, h


def bytes_to_cv2(image_bytes: bytes) -> np.ndarray:
    guard_input_size(image_bytes)
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_UNCHANGED)
    if img is not None and img.ndim == 3 and img.shape[2] == 4:
        # Recorte com transparência: o fundo invisível guarda preto por baixo, e
        # ignorar o alfa punha o texto escuro sobre preto. Papel é branco.
        cheio = 65535.0 if img.dtype == np.uint16 else 255.0
        alfa = img[..., 3:].astype(np.float32) / cheio
        cor = img[..., :3].astype(np.float32) * (255.0 / cheio)
        img = np.rint(cor * alfa + 255.0 * (1.0 - alfa)).astype(np.uint8)
    else:
        # IMREAD_COLOR também endireita a foto pelo EXIF; UNCHANGED não.
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        raise erro(
            422, "formato_nao_reconhecido",
            "Formato de imagem não reconhecido. Use PNG, JPEG, WebP ou BMP.",
        )
    return img


def para_pil(img: np.ndarray) -> Image.Image:
    return Image.fromarray(img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2RGB))


def encode_png(result: np.ndarray, proveniencia: dict | None = None) -> bytes:
    """
    Codifica o resultado em PNG, embutindo a proveniência em chunks tEXt.

    A proveniência viaja dentro do arquivo, é invisível para quem só olha a
    imagem e não altera um único pixel. É o que separa "melhorei um print" de
    "apliquei uma transformação documentada e reproduzível sobre um original
    identificável" -- ver a skill `evidencia-contabil`.
    """
    pil = para_pil(result)
    info = PngInfo()
    if proveniencia:
        for chave, valor in proveniencia.items():
            info.add_text(chave, str(valor))

    buf = io.BytesIO()
    try:
        pil.save(buf, format="PNG", compress_level=4, pnginfo=info)
    except Exception:
        raise erro(500, "falha_ao_codificar", "Falha ao codificar o resultado em PNG.")
    return buf.getvalue()


def hash_dos_pixels(result: np.ndarray) -> str:
    """SHA-256 dos pixels em RGB, linha a linha (tons de cinza valem como RGB)."""
    rgb = cv2.cvtColor(result, cv2.COLOR_GRAY2RGB if result.ndim == 2 else cv2.COLOR_BGR2RGB)
    return hashlib.sha256(rgb.tobytes()).hexdigest()


def montar_proveniencia(contents: bytes, headers: dict, result: np.ndarray) -> dict:
    """
    O que precisa estar em cada resultado para ele se sustentar como prova:
    de que original veio, quando, o que foi feito, com qual versão, e a
    declaração de que nada foi sintetizado.
    """
    return {
        "Software": f"Onca Printada {PIPELINE_VERSION}",
        # A versão das bibliotecas muda arredondamento; sem ela, "mesma versão do
        # pipeline" não garantia a mesma saída.
        "OncaBibliotecas": f"opencv {cv2.__version__}, numpy {np.__version__}",
        # Hash dos PIXELS, não do arquivo: o arquivo leva a hora dentro e nunca
        # se repete. É este que se compara para provar que ninguém editou.
        "OncaPixelsSHA256": hash_dos_pixels(result),
        "OncaOriginalSHA256": hashlib.sha256(contents).hexdigest(),
        "OncaProcessadoEm": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "OncaModo": headers.get("X-Image-Mode", ""),
        "OncaIntensidade": headers.get("X-Image-Strength", ""),
        "OncaEscala": headers.get("X-Scale-Factor", ""),
        "OncaDimensaoOriginal": f'{headers.get("X-Original-Width","")}x'
                                f'{headers.get("X-Original-Height","")}',
        "OncaDeclaracao": (
            "Transformacao deterministica (interpolacao, filtro e correcao "
            "tonal) do arquivo original identificado por OncaOriginalSHA256. "
            "Nenhum conteudo foi sintetizado ou gerado por IA."
        ),
    }


# ---------------------------------------------------------------------------
# Conferência de leitura (OCR)
# ---------------------------------------------------------------------------
#
# O OCR aqui NÃO transcreve para substituir: ele CONFERE. A pergunta que ele
# responde é "alguém vai conseguir ler este número no meu parecer?", e a saída
# mais valiosa é o alerta de baixa confiança -- porque o único conserto real
# para texto pequeno demais é refazer a captura na origem, e só o humano pode
# fazer isso. Trocar o pixel pelo texto reconhecido seria transformar a imagem
# numa transcrição sem fé pública (ver skill `evidencia-contabil`).

# Abaixo disto a palavra entra na lista de conferência. Tesseract dá confiança
# de 0 a 100; 70 é onde, na prática, o erro de leitura deixa de ser raro.
OCR_LIMITE_PADRAO = int(os.getenv("OCR_LIMITE", "70"))

# Um token que é só dígito, separador de milhar, vírgula ou sinal. Num
# documento contábil, é onde uma leitura errada custa caro.
NUMERICO_RE = re.compile(r"^[\d.,\-()R$/%\s]+$")


@lru_cache(maxsize=1)
def ocr_disponivel() -> bool:
    """
    O binário do tesseract é de sistema e pode não estar instalado. Guardado:
    sem isso, cada /health (a cada 30 s) abria um processo só para perguntar.
    """
    if pytesseract is None:
        return False
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def analisar_dados_ocr(dados: dict, limite: int = OCR_LIMITE_PADRAO) -> dict:
    """
    Resume a saída bruta do `image_to_data`.

    Função pura de propósito: é o miolo da conferência e precisa ser testável
    sem o binário do tesseract instalado.
    """
    textos = dados.get("text", []) or []
    confs = dados.get("conf", []) or []

    palavras = []
    for i, bruto in enumerate(textos):
        texto = (bruto or "").strip()
        if not texto:
            continue
        try:
            conf = float(confs[i])
        except (IndexError, TypeError, ValueError):
            continue
        if conf < 0:  # -1 marca bloco/linha, não palavra
            continue
        palavras.append({
            "texto": texto,
            "confianca": round(conf, 1),
            "numerico": bool(NUMERICO_RE.match(texto)),
            "caixa": {
                "x": int(dados.get("left", [0] * len(textos))[i]),
                "y": int(dados.get("top", [0] * len(textos))[i]),
                "largura": int(dados.get("width", [0] * len(textos))[i]),
                "altura": int(dados.get("height", [0] * len(textos))[i]),
            },
        })

    suspeitas = [p for p in palavras if p["confianca"] < limite]
    # O que é número vem primeiro, e dentro disso o pior primeiro: é a ordem em
    # que o usuário quer conferir.
    suspeitas.sort(key=lambda p: (not p["numerico"], p["confianca"]))

    media = (
        round(sum(p["confianca"] for p in palavras) / len(palavras), 1)
        if palavras else 0.0
    )

    return {
        "limite": limite,
        "confianca_media": media,
        "total_palavras": len(palavras),
        "total_suspeitas": len(suspeitas),
        "suspeitas_numericas": sum(1 for p in suspeitas if p["numerico"]),
        # Só o que está em dúvida. O texto inteiro não sai daqui: a tela não o
        # usa e ele é o balancete completo em forma de dado pessoal (R16, R21).
        "suspeitas": suspeitas[:60],
    }


def conferir_leitura(img: np.ndarray, limite: int = OCR_LIMITE_PADRAO) -> dict:
    """Roda o OCR sobre o resultado JÁ processado e resume a confiança."""
    pil = para_pil(img)
    try:
        dados = pytesseract.image_to_data(
            pil, lang=os.getenv("OCR_LANG", "por"),
            output_type=pytesseract.Output.DICT, timeout=OCR_TEMPO_MAX,
        )
    except RuntimeError as e:  # é assim que o pytesseract avisa que estourou
        raise erro(504, "ocr_demorou",
                   "A conferência demorou demais. Recorte a área que interessa.") from e
    resumo = analisar_dados_ocr(dados, limite)
    resumo["largura"] = int(pil.width)
    resumo["altura"] = int(pil.height)
    return resumo


# ---------------------------------------------------------------------------
# Cache (Melhoria 5)
# ---------------------------------------------------------------------------

def cache_path(file_hash: str) -> str:
    """
    Traduz um hash vindo do cliente para um caminho dentro do CACHE_DIR.

    O formato exato (16 digitos hex) e a unica defesa que importa aqui: sem ela,
    file_hash="../../algum/arquivo" faz cache_load APAGAR um arquivo qualquer do
    disco -- porque o caminho expirado e removido antes de ser lido.
    """
    if not HASH_RE.match(file_hash):
        raise erro(422, "cache_identificador_invalido", "Identificador de cache inválido.")
    return os.path.join(CACHE_DIR, file_hash)


def cache_cleanup():
    """
    Remove o que expirou e, se ainda passar da cota, o mais antigo primeiro.

    A cota existe porque o TTL sozinho não limita nada: meia hora de uso
    intenso cabe muitos gigabytes.
    """
    now = time.time()
    vivos: list[tuple[float, int, str]] = []
    try:
        nomes = os.listdir(CACHE_DIR)
    except OSError:
        return

    def apagar(caminho: str) -> None:
        # Um arquivo por vez: outra requisição pode tê-lo apagado antes, e isso
        # não é motivo para desistir de limpar os outros.
        try:
            os.remove(caminho)
        except OSError:
            pass

    for fname in nomes:
        # So mexe no que este servico criou; o TMPDIR e compartilhado.
        if not HASH_RE.match(fname.removesuffix(".tmp").split(".")[0]):
            continue
        fpath = os.path.join(CACHE_DIR, fname)
        try:
            st = os.stat(fpath)
        except OSError:
            continue
        if now - st.st_mtime > CACHE_TTL:
            apagar(fpath)
        else:
            vivos.append((st.st_mtime, st.st_size, fpath))

    total = sum(tam for _, tam, _ in vivos)
    if total > CACHE_MAX_BYTES:
        for _, tam, fpath in sorted(vivos):
            apagar(fpath)
            total -= tam
            if total <= CACHE_MAX_BYTES:
                break
        log_event("cache_cota_atingida", bytes_restantes=total)


def cache_store(contents: bytes) -> str:
    """Salva conteudo no cache e retorna o hash."""
    file_hash = hashlib.sha256(contents).hexdigest()[:16]
    destino = cache_path(file_hash)
    # Escreve de lado e troca de uma vez: quem lê o mesmo hash ao mesmo tempo
    # nunca encontra meia imagem.
    provisorio = f"{destino}.{secrets.token_hex(4)}.tmp"
    with open(provisorio, "wb") as f:
        f.write(contents)
    os.replace(provisorio, destino)
    return file_hash


def cache_load(file_hash: str) -> bytes | None:
    """Carrega conteudo do cache pelo hash. Retorna None se nao encontrado/expirado."""
    path = cache_path(file_hash)
    try:
        if time.time() - os.path.getmtime(path) > CACHE_TTL:
            os.remove(path)
            return None
        # Touch para estender TTL durante uso ativo
        os.utime(path, None)
        with open(path, "rb") as f:
            return f.read()
    except OSError:  # sumiu entre a pergunta e a leitura: é o mesmo que não ter
        return None


def do_cache(file_hash: str) -> bytes:
    contents = cache_load(file_hash)
    if contents is None:
        raise erro(404, "cache_expirado",
                   "Imagem não encontrada no cache. Envie novamente.")
    return contents


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

router = APIRouter()


class Mode(str, Enum):
    auto = "auto"
    color = "color"
    bw = "bw"
    highcontrast = "highcontrast"
    scan = "scan"
    text = "text"


class Strength(str, Enum):
    auto = "auto"
    light = "light"
    medium = "medium"
    heavy = "heavy"


def process_image(img: np.ndarray, mode: str, strength: str, orig_w: int, orig_h: int):
    """
    Processa a imagem com o modo e intensidade especificados.
    Retorna (result_array, extra_headers_dict).
    """
    start_time = time.time()
    quality_info = None

    # Auto-deteccao (Melhoria 1)
    if mode == "auto" or strength == "auto":
        quality_info = analyze_input_quality(img)

    actual_strength = strength
    if strength == "auto":
        actual_strength = "medium"

    actual_mode = mode
    mode_reason = None
    mode_signal = None
    if mode == "auto":
        actual_mode, mode_reason, mode_signal = detect_mode(img)

    result, scale_factor = imagem.processar(img, actual_mode, actual_strength)
    if actual_mode == "scan":
        # O pipeline de papel não tem intensidade; ecoar a pedida seria mentira.
        actual_strength = "n/a"

    elapsed = int((time.time() - start_time) * 1000)

    if len(result.shape) == 2:
        out_h, out_w = result.shape
    else:
        out_h, out_w = result.shape[:2]

    headers = {
        "X-Image-Width": str(out_w),
        "X-Image-Height": str(out_h),
        "X-Image-Mode": actual_mode,
        "X-Image-Strength": actual_strength,
        "X-Original-Width": str(orig_w),
        "X-Original-Height": str(orig_h),
        "X-Scale-Factor": f"{scale_factor:.2f}",
        "X-Processing-Time-Ms": str(elapsed),
    }

    if mode_reason:
        # Código, não frase: quem escreve o texto é a interface, no idioma dela.
        headers["X-Mode-Reason"] = mode_reason
        if mode_signal is not None:
            headers["X-Mode-Signal"] = str(mode_signal)

    if quality_info:
        headers["X-Quality-Score"] = str(quality_info["score"])
        if quality_info["warnings"]:
            # Código, não frase (R17c).
            headers["X-Quality-Warning"] = quality_info["warnings"][0]

    return result, headers


async def read_limited(file: UploadFile) -> bytes:
    """
    Le o upload em blocos e aborta assim que passa do limite.

    `await file.read()` sem argumento carrega o corpo inteiro na memoria antes
    de qualquer checagem -- e o `client_max_body_size` do nginx nao protege
    quem fala com o backend direto.
    """
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_FILE_SIZE:
            raise erro(
                413, "arquivo_grande_demais",
                f"Arquivo muito grande (acima de "
                f"{MAX_FILE_SIZE // (1024 * 1024)} MB). "
                f"Tente reduzir a resolução ou recortar a imagem.",
                limite_mb=MAX_FILE_SIZE // (1024 * 1024),
            )
        chunks.append(chunk)
    return b"".join(chunks)


def run_pipeline(contents: bytes, mode: str, strength: str, store: bool):
    """
    Decode -> pipeline -> encode PNG. Sincrono de proposito: e chamado por
    run_in_threadpool para nao bloquear o event loop.
    """
    with vaga():
        img = bytes_to_cv2(contents)
        orig_h, orig_w = img.shape[:2]
        # Só depois de decodificar: o que não é imagem não ocupa o cache.
        if store:
            cache_cleanup()
            cache_store(contents)
        result, headers = process_image(img, mode, strength, orig_w, orig_h)
        completo = hashlib.sha256(contents).hexdigest()
        headers["X-File-Hash"] = completo[:16]
        headers["X-Pipeline-Version"] = PIPELINE_VERSION
        # Hash completo do original: o de 16 dígitos é chave de cache, não
        # identificação de prova. A prancha A4 imprime este.
        headers["X-Original-SHA256"] = completo
        png = encode_png(result, montar_proveniencia(contents, headers, result))

    headers["Access-Control-Expose-Headers"] = ",".join(headers.keys())
    log_event(
        "enhance",
        modo_pedido=mode, modo_aplicado=headers.get("X-Image-Mode"),
        intensidade=headers.get("X-Image-Strength"),
        ms=int(headers.get("X-Processing-Time-Ms", 0)),
        entrada_px=orig_w * orig_h, saida_bytes=len(png), cache=not store,
    )
    return png, headers


@router.post("/enhance")
async def enhance_image(
    file: UploadFile = File(...),
    mode: Mode = Query(default=Mode.auto),
    strength: Strength = Query(default=Strength.auto),
):
    if file.content_type and file.content_type not in ALLOWED_TYPES:
        raise erro(
            422, "tipo_nao_suportado",
            f"Formato '{file.content_type}' não suportado. "
            f"Use PNG, JPEG, WebP ou BMP.",
            tipo=file.content_type,
        )

    contents = await read_limited(file)

    if len(contents) == 0:
        raise erro(422, "arquivo_vazio", "Arquivo vazio. Selecione uma imagem válida.")

    # OpenCV e NumPy sao CPU-bound; rodar dentro do event loop trava TODAS as
    # requisicoes -- inclusive o /health -- enquanto o pipeline processa.
    png, headers = await run_in_threadpool(
        run_pipeline, contents, mode.value, strength.value, True
    )
    return StreamingResponse(
        io.BytesIO(png),
        media_type="image/png",
        headers=headers,
    )


@router.post("/enhance-cached")
async def enhance_cached(
    file_hash: str = Query(...),
    mode: Mode = Query(default=Mode.auto),
    strength: Strength = Query(default=Strength.auto),
):
    """Re-processa uma imagem ja enviada usando o cache. Evita re-upload."""
    png, headers = await run_in_threadpool(
        lambda: run_pipeline(do_cache(file_hash), mode.value, strength.value, False)
    )
    return StreamingResponse(
        io.BytesIO(png),
        media_type="image/png",
        headers=headers,
    )


@router.post("/analyze")
async def analyze_image(file: UploadFile = File(...)):
    """Analisa qualidade da imagem sem processar. Retorna score e recomendacao."""
    contents = await read_limited(file)
    if len(contents) == 0:
        raise erro(422, "arquivo_vazio", "Arquivo vazio. Selecione uma imagem válida.")

    def work():
        with vaga():
            img = bytes_to_cv2(contents)
            info = analyze_input_quality(img)
        h, w = img.shape[:2]
        info["width"] = w
        info["height"] = h
        return info

    return await run_in_threadpool(work)


@router.post("/conferir")
async def conferir(
    file_hash: str = Query(...),
    mode: Mode = Query(default=Mode.auto),
    strength: Strength = Query(default=Strength.auto),
    limite: int = Query(default=OCR_LIMITE_PADRAO, ge=0, le=100),
):
    """
    Confere se o RESULTADO ficou legível, e aponta onde não ficou.

    Não devolve o texto para substituir a imagem: devolve a lista de trechos
    que o reconhecimento leu com baixa confiança, para o usuário decidir se
    refaz a captura na origem.
    """
    if not ocr_disponivel():
        raise erro(
            503, "ocr_indisponivel",
            "Conferência de leitura indisponível: o servidor não tem o "
            "reconhecedor de texto instalado.",
        )

    def trabalho():
        contents = do_cache(file_hash)
        with vaga():
            img = bytes_to_cv2(contents)
            orig_h, orig_w = img.shape[:2]
            modo = mode.value
            if modo == "auto":  # decide com a imagem inteira, como em /enhance
                modo = imagem.detect_mode(img)[0]
            if modo != "scan":  # no papel, são as linhas que dizem a inclinação
                img = imagem.sem_reguas(img)
            resultado, _ = process_image(img, modo, strength.value, orig_w, orig_h)
            return conferir_leitura(resultado, limite)

    resumo = await run_in_threadpool(trabalho)
    log_event(
        "conferir",
        palavras=resumo["total_palavras"],
        suspeitas=resumo["total_suspeitas"],
        confianca=resumo["confianca_media"],
    )
    return resumo


@router.get("/health")
def health():
    return {"status": "ok", "ocr": ocr_disponivel()}


# Caminho canônico. Existe agora porque criar /v1 depois, com clientes já
# apontando para a raiz, custa uma migração; agora custa duas linhas.
app.include_router(router, prefix="/v1")
# Sem prefixo: mantém o frontend atual e qualquer script existente funcionando.
app.include_router(router)
