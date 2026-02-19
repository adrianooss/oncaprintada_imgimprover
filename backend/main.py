from fastapi import FastAPI, File, UploadFile, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from enum import Enum
import cv2
import numpy as np
from PIL import Image, ImageEnhance
import io
import hashlib
import os
import time
import tempfile

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
MAX_OUTPUT_WIDTH = 4000
ALLOWED_TYPES = {"image/png", "image/jpeg", "image/webp", "image/bmp", "image/tiff"}

# Cache directory for re-processing without re-upload (Melhoria 5)
CACHE_DIR = os.path.join(tempfile.gettempdir(), "oncaprintada_cache")
CACHE_TTL = 30 * 60  # 30 minutes
os.makedirs(CACHE_DIR, exist_ok=True)

app = FastAPI(title="Onça Printada API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def bytes_to_cv2(image_bytes: bytes) -> np.ndarray:
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(
            status_code=422,
            detail="Formato de imagem não reconhecido. Use PNG, JPEG, WebP ou BMP.",
        )
    return img


# ---------------------------------------------------------------------------
# Melhoria 2: Upscaling inteligente
# ---------------------------------------------------------------------------

def smart_upscale(img: np.ndarray, target_width: int = 2400) -> tuple[np.ndarray, float]:
    """
    Upscale inteligente que adapta estrategia ao fator de escala.

    - Fator <= 2x: Lanczos (excelente nesse range)
    - Fator 2x-4x: INTER_CUBIC em 2 passos com bilateral leve entre eles
    - Fator > 4x: limita a 3x para evitar distorcao grave

    Retorna (imagem, fator_de_escala_aplicado).
    """
    h, w = img.shape[:2]
    if w >= target_width:
        return img, 1.0

    target_width = min(target_width, MAX_OUTPUT_WIDTH)
    scale = target_width / w

    if scale <= 2.0:
        # Lanczos eh excelente ate 2x
        result = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_LANCZOS4)
        return result, scale

    if scale <= 4.0:
        # 2 passos: primeiro CUBIC ate metade, bilateral leve, depois Lanczos o restante
        step1_scale = scale ** 0.5  # raiz quadrada divide em 2 passos iguais
        img = cv2.resize(img, None, fx=step1_scale, fy=step1_scale, interpolation=cv2.INTER_CUBIC)
        # Bilateral leve entre passos para suavizar artifacts sem borrar bordas
        img = cv2.bilateralFilter(img, 5, 20, 20)
        remaining = scale / step1_scale
        result = cv2.resize(img, None, fx=remaining, fy=remaining, interpolation=cv2.INTER_LANCZOS4)
        return result, scale

    # Fator > 4x: limitar a 3x para nao produzir lixo
    capped_scale = 3.0
    step1_scale = capped_scale ** 0.5
    img = cv2.resize(img, None, fx=step1_scale, fy=step1_scale, interpolation=cv2.INTER_CUBIC)
    img = cv2.bilateralFilter(img, 5, 20, 20)
    remaining = capped_scale / step1_scale
    result = cv2.resize(img, None, fx=remaining, fy=remaining, interpolation=cv2.INTER_LANCZOS4)
    return result, capped_scale


def gentle_sharpen(img: np.ndarray, strength: float = 0.5, sigma: float = 3.0) -> np.ndarray:
    """Unsharp mask. sigma controla a frequencia alvo do sharpen."""
    blurred = cv2.GaussianBlur(img, (0, 0), sigma)
    return cv2.addWeighted(img, 1.0 + strength, blurred, -strength, 0)


# ---------------------------------------------------------------------------
# Melhoria 1: Auto-deteccao de qualidade
# ---------------------------------------------------------------------------

def analyze_input_quality(img: np.ndarray) -> dict:
    """
    Analisa a qualidade da imagem de entrada para decidir intensidade do processamento.

    Retorna dict com:
    - score: 0.0 (pessima) a 1.0 (excelente)
    - suggested_strength: "light" | "medium" | "heavy"
    - warnings: lista de avisos
    - details: metricas individuais
    """
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    warnings = []
    details = {}

    # 1. Dimensoes -- baseado em pixel count (screenshots contabeis sao frequentemente
    # faixas horizontais largas e baixas, ex: 1500x243, que nao devem ser penalizadas)
    pixel_count = w * h
    if pixel_count < 50_000:  # ~220x220 ou menor
        dim_score = 0.1
        warnings.append(f"Imagem muito pequena ({w}×{h}). Ampliação limitada para evitar distorção.")
    elif pixel_count < 200_000:  # ~450x450 ou menor
        dim_score = 0.35
        warnings.append(f"Imagem pequena ({w}×{h}). Resultados podem ter perda de nitidez.")
    elif pixel_count < 500_000:
        dim_score = 0.6
    elif pixel_count > 2_000_000:
        dim_score = 1.0
    else:
        dim_score = 0.8
    details["dimensoes"] = round(dim_score, 2)

    # 2. Contraste -- desvio padrao do histograma
    std_dev = float(np.std(gray))
    if std_dev > 60:
        contrast_score = 1.0
    elif std_dev > 40:
        contrast_score = 0.7
    elif std_dev > 25:
        contrast_score = 0.4
    else:
        contrast_score = 0.2
    details["contraste"] = round(contrast_score, 2)

    # 3. Nitidez -- variancia do Laplaciano
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if laplacian_var > 500:
        sharpness_score = 1.0
    elif laplacian_var > 200:
        sharpness_score = 0.7
    elif laplacian_var > 50:
        sharpness_score = 0.4
    else:
        sharpness_score = 0.15
    details["nitidez"] = round(sharpness_score, 2)

    # 4. Texto claro -- porcentagem de pixels cinza medio (100-220) perto de fundo branco
    bg_mask = gray > 230
    light_text = (gray >= 100) & (gray <= 220)
    if bg_mask.sum() > 0:
        light_text_ratio = light_text.sum() / max(bg_mask.sum(), 1)
        text_score = max(0.0, 1.0 - light_text_ratio * 2)
    else:
        text_score = 0.8
    details["texto_claro"] = round(text_score, 2)

    # Score final ponderado — dimensoes sao o maior indicador para screenshots
    score = (dim_score * 0.40 + contrast_score * 0.20 +
             sharpness_score * 0.15 + text_score * 0.25)
    score = round(min(1.0, max(0.0, score)), 2)

    # Decisao de intensidade
    if score >= 0.70:
        suggested = "light"
    elif score >= 0.45:
        suggested = "medium"
    else:
        suggested = "heavy"

    return {
        "score": score,
        "suggested_strength": suggested,
        "warnings": warnings,
        "details": details,
    }


# ---------------------------------------------------------------------------
# Melhoria 3: Mascara de cromaticidade (protege highlights coloridos)
# ---------------------------------------------------------------------------

def compute_chroma_mask(lab: np.ndarray, threshold: float = 50.0) -> np.ndarray:
    """
    Calcula mascara de protecao baseada na cromaticidade (saturacao) no espaco LAB.

    Pixels com alta cromaticidade (highlights coloridos, fundos vermelhos,
    anotacoes manuais) recebem valor alto na mascara = menos processamento.

    Retorna mascara float32 de 0.0 (sem protecao) a 1.0 (protecao total).
    """
    l, a, b = cv2.split(lab)

    # Canal A e B no LAB do OpenCV: 0-255 com 128 = neutro
    a_centered = a.astype(np.float32) - 128.0
    b_centered = b.astype(np.float32) - 128.0

    chroma = np.sqrt(a_centered ** 2 + b_centered ** 2)

    # Mascara proporcional: chroma 0-30 = sem protecao, 30-threshold = crescente, >threshold = total
    mask = np.clip((chroma - 20.0) / (threshold - 20.0), 0.0, 1.0)

    return mask


# ---------------------------------------------------------------------------
# Melhoria 4: Mascara de fundo estrutural (protege linhas alternadas)
# ---------------------------------------------------------------------------

def compute_bg_protection_mask(l_channel: np.ndarray) -> np.ndarray:
    """
    Detecta regioes de fundo uniforme (linhas alternadas de tabelas, areas brancas)
    que nao devem receber gamma agressivo.

    Fundo uniforme = L > 215 E variancia local baixa.

    Retorna mascara float32 de 0.0 (nao proteger) a 1.0 (proteger totalmente).
    """
    l_float = l_channel.astype(np.float32)

    # Variancia local usando box filter
    mean = cv2.blur(l_float, (15, 15))
    mean_sq = cv2.blur(l_float ** 2, (15, 15))
    variance = mean_sq - mean ** 2
    variance = np.maximum(variance, 0)
    std_local = np.sqrt(variance)

    # Fundo claro com baixa variancia = area uniforme (fundo de tabela)
    bright_mask = l_float > 215.0
    uniform_mask = std_local < 10.0

    # Combinar: regioes claras E uniformes recebem protecao
    bg_mask = (bright_mask & uniform_mask).astype(np.float32)

    # Suavizar bordas da mascara para evitar transicoes abruptas
    bg_mask = cv2.GaussianBlur(bg_mask, (11, 11), 0)

    return bg_mask


# ---------------------------------------------------------------------------
# Escurecimento seletivo de texto claro (Melhoria 1 original - mantido)
# ---------------------------------------------------------------------------

def darken_light_text(gray: np.ndarray, strength: str = "medium") -> np.ndarray:
    """
    Detecta texto cinza claro sobre fundo branco e escurece seletivamente.
    """
    result = gray.astype(np.float32)

    bg_mask = gray > 230
    light_text_mask = (gray >= 100) & (gray <= 220)

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    near_bg = cv2.dilate(bg_mask.astype(np.uint8), kernel, iterations=2) > 0
    text_to_darken = light_text_mask & near_bg & ~bg_mask

    factor = {"light": 0.70, "medium": 0.55, "heavy": 0.40}[strength]
    pixels = result[text_to_darken]
    result[text_to_darken] = pixels * factor

    return np.clip(result, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Gamma com protecao de mascaras (Melhorias 3+4 integradas)
# ---------------------------------------------------------------------------

def protected_gamma(l_channel: np.ndarray, gamma: float,
                    chroma_mask: np.ndarray = None,
                    bg_mask: np.ndarray = None) -> np.ndarray:
    """
    Aplica gamma correction no canal L com protecao de mascaras.

    - chroma_mask: protege highlights coloridos (do compute_chroma_mask)
    - bg_mask: protege fundos estruturais (do compute_bg_protection_mask)

    Pixels protegidos recebem gamma reduzido proporcionalmente.
    """
    inv_gamma = 1.0 / gamma
    table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype(np.uint8)

    l_gamma = cv2.LUT(l_channel, table)

    # Combinar mascaras de protecao
    protection = np.zeros(l_channel.shape, dtype=np.float32)
    if chroma_mask is not None:
        protection = np.maximum(protection, chroma_mask)
    if bg_mask is not None:
        protection = np.maximum(protection, bg_mask * 0.6)  # fundo recebe 60% protecao

    if protection.max() > 0:
        l_orig = l_channel.astype(np.float32)
        l_new = l_gamma.astype(np.float32)
        result = l_new * (1.0 - protection) + l_orig * protection
        return np.clip(result, 0, 255).astype(np.uint8)

    return l_gamma


def protected_clahe(l_channel: np.ndarray, clip_limit: float,
                    chroma_mask: np.ndarray = None) -> np.ndarray:
    """
    CLAHE no canal L com protecao de cromaticidade.
    Pixels coloridos recebem menos CLAHE.
    """
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(8, 8))
    l_clahe = clahe.apply(l_channel)

    if chroma_mask is not None and chroma_mask.max() > 0:
        l_orig = l_channel.astype(np.float32)
        l_new = l_clahe.astype(np.float32)
        result = l_new * (1.0 - chroma_mask) + l_orig * chroma_mask
        return np.clip(result, 0, 255).astype(np.uint8)

    return l_clahe


# ---------------------------------------------------------------------------
# Denoise inteligente
# ---------------------------------------------------------------------------

def smart_denoise(img: np.ndarray, strength: str = "medium", is_scan: bool = False):
    """
    Para screenshots: bilateral filter (preserva bordas de texto)
    Para scans: NLMeans (melhor com ruido de papel/scanner)
    """
    if is_scan:
        if len(img.shape) == 2:
            h = {"light": 6, "medium": 10, "heavy": 14}[strength]
            return cv2.fastNlMeansDenoising(img, None, h, 7, 21)
        else:
            h = {"light": 4, "medium": 8, "heavy": 12}[strength]
            return cv2.fastNlMeansDenoisingColored(img, None, h, h, 7, 21)
    else:
        params = {
            "light":  (5,  25, 25),
            "medium": (7,  40, 40),
            "heavy":  (9,  60, 60),
        }[strength]
        d, sc, ss = params
        return cv2.bilateralFilter(img, d, sc, ss)


# ---------------------------------------------------------------------------
# Enhancement pipelines
# ---------------------------------------------------------------------------

def enhance_screenshot(img: np.ndarray, strength: str = "medium") -> tuple[np.ndarray, float]:
    """
    COLORIDO - para screenshots de sistemas web/ERP.

    Pipeline v3 com mascaras de protecao:
    1. Smart upscale (Melhoria 2)
    2. Bilateral denoise
    3. LAB split
    4. Gamma com protecao de chroma + fundo (Melhorias 3+4)
    5. CLAHE com protecao de chroma (Melhoria 3)
    6. Gentle sharpen
    """
    target = 3200 if strength == "heavy" else 2400
    img, scale_factor = smart_upscale(img, target)

    img = smart_denoise(img, strength, is_scan=False)

    # LAB split -- A e B NUNCA sao tocados
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)

    # Mascaras de protecao
    chroma_mask = compute_chroma_mask(lab)
    bg_mask = compute_bg_protection_mask(l)

    # Gamma com protecao
    gamma = {"light": 0.88, "medium": 0.78, "heavy": 0.65}[strength]
    l = protected_gamma(l, gamma, chroma_mask, bg_mask)

    # CLAHE com protecao
    clip = {"light": 1.0, "medium": 1.5, "heavy": 2.0}[strength]
    l = protected_clahe(l, clip, chroma_mask)

    # Merge: A e B intocados
    enhanced = cv2.merge([l, a, b])
    enhanced = cv2.cvtColor(enhanced, cv2.COLOR_LAB2BGR)

    # Sharpen
    sharp = {"light": 0.25, "medium": 0.4, "heavy": 0.6}[strength]
    enhanced = gentle_sharpen(enhanced, sharp)

    return enhanced, scale_factor


def enhance_screenshot_bw(img: np.ndarray, strength: str = "medium") -> tuple[np.ndarray, float]:
    """
    P&B - para screenshots quando cor nao importa.
    """
    target = 3200 if strength == "heavy" else 2400
    img, scale_factor = smart_upscale(img, target)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = smart_denoise(gray, strength, is_scan=False)

    # Gamma
    gamma = {"light": 0.85, "medium": 0.70, "heavy": 0.55}[strength]
    inv_gamma = 1.0 / gamma
    table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype(np.uint8)
    gray = cv2.LUT(gray, table)

    # Escurecer texto claro
    gray = darken_light_text(gray, strength)

    # CLAHE
    clip = {"light": 1.0, "medium": 1.5, "heavy": 2.5}[strength]
    gray = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8)).apply(gray)

    # Sharpen
    sharp = {"light": 0.25, "medium": 0.4, "heavy": 0.6}[strength]
    gray = gentle_sharpen(gray, sharp)

    # Contrast boost
    pil = Image.fromarray(gray)
    contrast = {"light": 1.1, "medium": 1.3, "heavy": 1.5}[strength]
    pil = ImageEnhance.Contrast(pil).enhance(contrast)

    return np.array(pil), scale_factor


def enhance_highcontrast(img: np.ndarray, strength: str = "medium") -> tuple[np.ndarray, float]:
    """
    ALTO CONTRASTE - acessibilidade.
    """
    target = 3200 if strength == "heavy" else 2400
    img, scale_factor = smart_upscale(img, target)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = smart_denoise(gray, strength, is_scan=False)

    gamma_val = {"light": 0.65, "medium": 0.50, "heavy": 0.38}[strength]
    inv_gamma = 1.0 / gamma_val
    table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype(np.uint8)
    gray = cv2.LUT(gray, table)

    gray = darken_light_text(gray, strength)

    clip = {"light": 2.5, "medium": 3.5, "heavy": 5.0}[strength]
    gray = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8)).apply(gray)

    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    result = gray.copy()
    result[mask == 255] = 255

    text_pixels = result[mask == 0].astype(np.int16)
    darken = {"light": 30, "medium": 50, "heavy": 70}[strength]
    result[mask == 0] = np.clip(text_pixels - darken, 0, 255).astype(np.uint8)

    sharp = {"light": 0.3, "medium": 0.4, "heavy": 0.5}[strength]
    result = gentle_sharpen(result, sharp)

    pil = Image.fromarray(result)
    boost = {"light": 1.3, "medium": 1.6, "heavy": 2.0}[strength]
    pil = ImageEnhance.Contrast(pil).enhance(boost)

    return np.array(pil), scale_factor


def enhance_scan(img: np.ndarray) -> tuple[np.ndarray, float]:
    """
    SCAN DE PAPEL - para fotos/scans de documentos impressos.
    """
    img, scale_factor = smart_upscale(img, 2400)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    gray = smart_denoise(gray, "heavy", is_scan=True)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)

    thresh = cv2.adaptiveThreshold(
        gray, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 21, 5,
    )

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    cleaned = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

    coords = np.column_stack(np.where(cleaned > 0))
    if len(coords) > 100:
        angle = cv2.minAreaRect(coords)[-1]
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle
        if abs(angle) > 0.5:
            h, w = cleaned.shape[:2]
            M = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
            cleaned = cv2.warpAffine(
                cleaned, M, (w, h),
                flags=cv2.INTER_CUBIC,
                borderMode=cv2.BORDER_REPLICATE,
            )

    return cleaned, scale_factor


# ---------------------------------------------------------------------------
# Melhoria 7: Modo Texto/Codigo para CSV
# ---------------------------------------------------------------------------

def enhance_text(img: np.ndarray, strength: str = "medium") -> tuple[np.ndarray, float]:
    """
    TEXTO / CODIGO - para screenshots de editores de texto, CSV, logs.

    Pipeline otimizada para monospaced text:
    1. Smart upscale
    2. Bilateral MINIMO (preserva caracteres finos)
    3. Gamma SUAVE (editores tem fundos proprios)
    4. SEM CLAHE (nao redistribuir histograma local)
    5. Sharpen com kernel menor (foca na borda dos caracteres)
    6. L-channel only (preserva syntax highlighting)
    """
    target = 3200 if strength == "heavy" else 2400
    img, scale_factor = smart_upscale(img, target)

    # Bilateral minimo -- so tira noise, nao borra caracteres finos
    params = {
        "light":  (3, 15, 15),
        "medium": (5, 20, 20),
        "heavy":  (5, 30, 30),
    }[strength]
    d, sc, ss = params
    img = cv2.bilateralFilter(img, d, sc, ss)

    # LAB -- processar apenas L, preservar A/B (highlighting)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)

    # Mascara de cromaticidade para proteger highlights ainda mais
    chroma_mask = compute_chroma_mask(lab, threshold=35.0)

    # Gamma SUAVE -- editores de texto tem fundos coloridos que nao devem escurecer
    gamma = {"light": 0.92, "medium": 0.88, "heavy": 0.82}[strength]
    l = protected_gamma(l, gamma, chroma_mask, None)

    # SEM CLAHE -- editores de texto com syntax highlighting ficam ruins com CLAHE
    # porque redistribui o histograma local e muda a percepcao das cores

    enhanced = cv2.merge([l, a, b])
    enhanced = cv2.cvtColor(enhanced, cv2.COLOR_LAB2BGR)

    # Sharpen com sigma menor (1.5 em vez de 3.0) -- foca nas bordas de caracteres
    sharp = {"light": 0.3, "medium": 0.5, "heavy": 0.7}[strength]
    enhanced = gentle_sharpen(enhanced, sharp, sigma=1.5)

    return enhanced, scale_factor


# ---------------------------------------------------------------------------
# Cache (Melhoria 5)
# ---------------------------------------------------------------------------

def cache_cleanup():
    """Remove arquivos de cache expirados."""
    now = time.time()
    try:
        for fname in os.listdir(CACHE_DIR):
            fpath = os.path.join(CACHE_DIR, fname)
            if os.path.isfile(fpath) and now - os.path.getmtime(fpath) > CACHE_TTL:
                os.remove(fpath)
    except OSError:
        pass


def cache_store(contents: bytes) -> str:
    """Salva conteudo no cache e retorna o hash."""
    file_hash = hashlib.sha256(contents).hexdigest()[:16]
    cache_path = os.path.join(CACHE_DIR, file_hash)
    with open(cache_path, "wb") as f:
        f.write(contents)
    return file_hash


def cache_load(file_hash: str) -> bytes | None:
    """Carrega conteudo do cache pelo hash. Retorna None se nao encontrado/expirado."""
    cache_path = os.path.join(CACHE_DIR, file_hash)
    if not os.path.isfile(cache_path):
        return None
    if time.time() - os.path.getmtime(cache_path) > CACHE_TTL:
        os.remove(cache_path)
        return None
    # Touch para estender TTL durante uso ativo
    os.utime(cache_path, None)
    return open(cache_path, "rb").read()


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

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
        actual_strength = quality_info["suggested_strength"]

    actual_mode = mode
    if mode == "auto":
        # Heuristica simples: usar colorido como default do auto
        actual_mode = "color"

    # Executar pipeline
    scale_factor = 1.0
    if actual_mode == "scan":
        result, scale_factor = enhance_scan(img)
    elif actual_mode == "bw":
        result, scale_factor = enhance_screenshot_bw(img, actual_strength)
    elif actual_mode == "highcontrast":
        result, scale_factor = enhance_highcontrast(img, actual_strength)
    elif actual_mode == "text":
        result, scale_factor = enhance_text(img, actual_strength)
    else:
        result, scale_factor = enhance_screenshot(img, actual_strength)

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

    if quality_info:
        headers["X-Quality-Score"] = str(quality_info["score"])
        headers["X-Quality-Strength"] = quality_info["suggested_strength"]
        if quality_info["warnings"]:
            headers["X-Quality-Warning"] = quality_info["warnings"][0]

    expose = ",".join(headers.keys())
    headers["Access-Control-Expose-Headers"] = expose

    return result, headers


@app.post("/enhance")
async def enhance_image(
    file: UploadFile = File(...),
    mode: Mode = Query(default=Mode.auto),
    strength: Strength = Query(default=Strength.auto),
):
    if file.content_type and file.content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Formato '{file.content_type}' não suportado. "
                   f"Use PNG, JPEG, WebP ou BMP.",
        )

    contents = await file.read()

    if len(contents) > MAX_FILE_SIZE:
        size_mb = len(contents) / (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"Arquivo muito grande ({size_mb:.1f} MB). "
                   f"O limite é {MAX_FILE_SIZE // (1024 * 1024)} MB. "
                   f"Tente reduzir a resolução ou recortar a imagem.",
        )

    if len(contents) == 0:
        raise HTTPException(
            status_code=422,
            detail="Arquivo vazio. Selecione uma imagem válida.",
        )

    # Cache: salvar para re-processamento futuro
    cache_cleanup()
    file_hash = cache_store(contents)

    img = bytes_to_cv2(contents)
    orig_h, orig_w = img.shape[:2]

    result, headers = process_image(img, mode.value, strength.value, orig_w, orig_h)
    headers["X-File-Hash"] = file_hash

    _, buffer = cv2.imencode(".png", result)
    return StreamingResponse(
        io.BytesIO(buffer.tobytes()),
        media_type="image/png",
        headers=headers,
    )


@app.post("/enhance-cached")
async def enhance_cached(
    file_hash: str = Query(...),
    mode: Mode = Query(default=Mode.auto),
    strength: Strength = Query(default=Strength.auto),
):
    """Re-processa uma imagem ja enviada usando o cache. Evita re-upload."""
    contents = cache_load(file_hash)
    if contents is None:
        raise HTTPException(
            status_code=404,
            detail="Imagem não encontrada no cache. Envie novamente.",
        )

    img = bytes_to_cv2(contents)
    orig_h, orig_w = img.shape[:2]

    result, headers = process_image(img, mode.value, strength.value, orig_w, orig_h)
    headers["X-File-Hash"] = file_hash

    _, buffer = cv2.imencode(".png", result)
    return StreamingResponse(
        io.BytesIO(buffer.tobytes()),
        media_type="image/png",
        headers=headers,
    )


@app.post("/analyze")
async def analyze_image(file: UploadFile = File(...)):
    """Analisa qualidade da imagem sem processar. Retorna score e recomendacao."""
    contents = await file.read()
    if len(contents) == 0:
        raise HTTPException(status_code=422, detail="Arquivo vazio.")

    img = bytes_to_cv2(contents)
    info = analyze_input_quality(img)
    h, w = img.shape[:2]
    info["width"] = w
    info["height"] = h
    return info


@app.get("/health")
def health():
    return {"status": "ok"}
