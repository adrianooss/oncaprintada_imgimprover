from fastapi import FastAPI, File, UploadFile, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from enum import Enum
import cv2
import numpy as np
from PIL import Image, ImageEnhance
import io

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
MAX_OUTPUT_WIDTH = 4000
ALLOWED_TYPES = {"image/png", "image/jpeg", "image/webp", "image/bmp", "image/tiff"}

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
            detail="Formato de imagem nao reconhecido. Use PNG, JPEG, WebP ou BMP.",
        )
    return img


def upscale(img: np.ndarray, target_width: int = 2400) -> np.ndarray:
    """Upscale with INTER_LANCZOS4 -- best for text. Only upscales, never shrinks."""
    h, w = img.shape[:2]
    if w >= target_width:
        return img
    target_width = min(target_width, MAX_OUTPUT_WIDTH)
    scale = target_width / w
    return cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_LANCZOS4)


def gentle_sharpen(img: np.ndarray, strength: float = 0.5) -> np.ndarray:
    """Unsharp mask -- much gentler than kernel sharpen. Preserves detail."""
    blurred = cv2.GaussianBlur(img, (0, 0), 3)
    return cv2.addWeighted(img, 1.0 + strength, blurred, -strength, 0)


# ---------------------------------------------------------------------------
# MELHORIA 1: Detecção seletiva de texto claro
# ---------------------------------------------------------------------------

def darken_light_text(gray: np.ndarray, strength: str = "medium") -> np.ndarray:
    """
    Detecta texto cinza claro sobre fundo branco e escurece seletivamente.

    Problema: sistemas contábeis usam cor cinza (#888, #999, #aaa) para
    valores numéricos. Isso fica quase invisível em screenshot.

    Solução: Detectar pixels que são "quase brancos mas não brancos" (meios-tons
    altos) que ficam próximos de pixels brancos puros -- esses são texto claro.
    Escurecer seletivamente esses pixels sem tocar no fundo.
    """
    result = gray.astype(np.float32)

    # Detectar fundo: pixels muito claros (> 230)
    bg_mask = gray > 230

    # Detectar "texto claro": pixels no range 120-220 (cinza médio a claro)
    # Esses são os números R$ 621,33 em cinza que precisam escurecer
    light_text_mask = (gray >= 100) & (gray <= 220)

    # Refinar: só considerar como "texto claro" se estiver perto de fundo branco
    # Dilatar a máscara de fundo para pegar vizinhança
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    near_bg = cv2.dilate(bg_mask.astype(np.uint8), kernel, iterations=2) > 0

    # Texto claro = meio-tom que está perto de fundo branco
    text_to_darken = light_text_mask & near_bg & ~bg_mask

    # Escurecer proporcionalmente: quanto mais claro o texto, mais escurecer
    # Um pixel de valor 200 (quase branco) precisa de mais ajuste que 130 (já escuro)
    factor = {"light": 0.70, "medium": 0.55, "heavy": 0.40}[strength]

    pixels = result[text_to_darken]
    # Mapear: pixel 200 -> ~110, pixel 150 -> ~82, pixel 120 -> ~66
    result[text_to_darken] = pixels * factor

    return np.clip(result, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# MELHORIA 3: Gamma correction adaptativa
# ---------------------------------------------------------------------------

def adaptive_gamma(gray: np.ndarray, strength: str = "medium") -> np.ndarray:
    """
    Gamma correction que escurece meios-tons sem afetar extremos.

    Melhor que CLAHE para screenshots porque:
    - CLAHE redistribui o histograma inteiro (pode clarear o que já é claro)
    - Gamma < 1 escurece seletivamente os meios-tons (o texto cinza)
      sem tocar no branco puro ou preto puro
    """
    gamma = {"light": 0.85, "medium": 0.70, "heavy": 0.55}[strength]

    # Build lookup table
    inv_gamma = 1.0 / gamma
    table = np.array([
        ((i / 255.0) ** inv_gamma) * 255
        for i in range(256)
    ]).astype(np.uint8)

    return cv2.LUT(gray, table)


def adaptive_gamma_color(img: np.ndarray, strength: str = "medium") -> np.ndarray:
    """Gamma correction on L channel only, preserving color."""
    gamma = {"light": 0.85, "medium": 0.75, "heavy": 0.60}[strength]

    inv_gamma = 1.0 / gamma
    table = np.array([
        ((i / 255.0) ** inv_gamma) * 255
        for i in range(256)
    ]).astype(np.uint8)

    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.LUT(l, table)
    result = cv2.merge([l, a, b])
    return cv2.cvtColor(result, cv2.COLOR_LAB2BGR)


# ---------------------------------------------------------------------------
# MELHORIA 4: Bilateral filter (preserva bordas, ideal para screenshots)
# ---------------------------------------------------------------------------

def smart_denoise(img: np.ndarray, strength: str = "medium", is_scan: bool = False):
    """
    Para screenshots: bilateral filter (preserva bordas de texto)
    Para scans: NLMeans (melhor com ruído de papel/scanner)
    """
    if is_scan:
        # NLMeans para scans -- lida com ruído gaussiano de scanner
        if len(img.shape) == 2:
            h = {"light": 6, "medium": 10, "heavy": 14}[strength]
            return cv2.fastNlMeansDenoising(img, None, h, 7, 21)
        else:
            h = {"light": 4, "medium": 8, "heavy": 12}[strength]
            return cv2.fastNlMeansDenoisingColored(img, None, h, h, 7, 21)
    else:
        # Bilateral para screenshots -- preserva bordas nítidas do texto renderizado
        # d=diameter, sigmaColor, sigmaSpace
        params = {
            "light":  (5,  25, 25),
            "medium": (7,  40, 40),
            "heavy":  (9,  60, 60),
        }[strength]
        d, sc, ss = params
        if len(img.shape) == 2:
            return cv2.bilateralFilter(img, d, sc, ss)
        else:
            return cv2.bilateralFilter(img, d, sc, ss)


# ---------------------------------------------------------------------------
# Enhancement pipelines (reescritos)
# ---------------------------------------------------------------------------

def enhance_screenshot(img: np.ndarray, strength: str = "medium") -> np.ndarray:
    """
    COLORIDO - para screenshots de sistemas web/ERP.

    Pipeline v2:
    1. Upscale (Lanczos)
    2. Bilateral denoise (preserva bordas)  [MELHORIA 4]
    3. Gamma correction no canal L apenas   [MELHORIA 3]
    4. CLAHE suave no canal L apenas        [MELHORIA 2: só L, nunca A/B]
    5. Gentle sharpen

    Canais A/B (cor) NUNCA são tocados = highlights preservados [MELHORIA 2]
    """
    if strength == "heavy":
        img = upscale(img, 3200)
    else:
        img = upscale(img, 2400)

    # Melhoria 4: bilateral em vez de NLMeans
    img = smart_denoise(img, strength, is_scan=False)

    # Melhoria 2+3: processar APENAS canal L, preservar A/B intactos
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)

    # Melhoria 3: gamma correction nos meios-tons
    gamma = {"light": 0.88, "medium": 0.78, "heavy": 0.65}[strength]
    inv_gamma = 1.0 / gamma
    table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype(np.uint8)
    l = cv2.LUT(l, table)

    # CLAHE suave -- complementa o gamma para detalhes locais
    clip = {"light": 1.0, "medium": 1.5, "heavy": 2.0}[strength]
    l = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8)).apply(l)

    # Merge: A e B intocados = cores/highlights 100% preservados
    enhanced = cv2.merge([l, a, b])
    enhanced = cv2.cvtColor(enhanced, cv2.COLOR_LAB2BGR)

    # Sharpen suave
    sharp = {"light": 0.25, "medium": 0.4, "heavy": 0.6}[strength]
    enhanced = gentle_sharpen(enhanced, sharp)

    return enhanced


def enhance_screenshot_bw(img: np.ndarray, strength: str = "medium") -> np.ndarray:
    """
    P&B - para screenshots quando cor não importa.

    Pipeline v2:
    1. Upscale
    2. Grayscale
    3. Bilateral denoise                   [MELHORIA 4]
    4. Gamma correction (meios-tons)       [MELHORIA 3]
    5. Escurecimento seletivo texto claro  [MELHORIA 1]
    6. CLAHE suave
    7. Gentle sharpen
    8. Contrast boost
    """
    if strength == "heavy":
        img = upscale(img, 3200)
    else:
        img = upscale(img, 2400)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Melhoria 4: bilateral preserva bordas do texto
    gray = smart_denoise(gray, strength, is_scan=False)

    # Melhoria 3: gamma correction -- escurece meios-tons (texto cinza)
    gray = adaptive_gamma(gray, strength)

    # Melhoria 1: escurecer texto claro seletivamente
    gray = darken_light_text(gray, strength)

    # CLAHE suave -- complementa gamma
    clip = {"light": 1.0, "medium": 1.5, "heavy": 2.5}[strength]
    gray = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8)).apply(gray)

    # Sharpen
    sharp = {"light": 0.25, "medium": 0.4, "heavy": 0.6}[strength]
    gray = gentle_sharpen(gray, sharp)

    # Contrast boost final
    pil = Image.fromarray(gray)
    contrast = {"light": 1.1, "medium": 1.3, "heavy": 1.5}[strength]
    pil = ImageEnhance.Contrast(pil).enhance(contrast)

    return np.array(pil)


def enhance_highcontrast(img: np.ndarray, strength: str = "medium") -> np.ndarray:
    """
    ALTO CONTRASTE - acessibilidade.

    Pipeline v2:
    1. Upscale
    2. Grayscale
    3. Bilateral denoise                   [MELHORIA 4]
    4. Gamma agressivo                     [MELHORIA 3]
    5. Escurecimento seletivo texto claro  [MELHORIA 1]
    6. Background whitening (Otsu)
    7. Text darkening
    8. Sharpen + contrast
    """
    if strength == "heavy":
        img = upscale(img, 3200)
    else:
        img = upscale(img, 2400)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Melhoria 4: bilateral
    gray = smart_denoise(gray, strength, is_scan=False)

    # Melhoria 3: gamma agressivo para escurecer texto
    gamma_val = {"light": 0.65, "medium": 0.50, "heavy": 0.38}[strength]
    inv_gamma = 1.0 / gamma_val
    table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype(np.uint8)
    gray = cv2.LUT(gray, table)

    # Melhoria 1: escurecer texto claro
    gray = darken_light_text(gray, strength)

    # CLAHE forte
    clip = {"light": 2.5, "medium": 3.5, "heavy": 5.0}[strength]
    gray = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8)).apply(gray)

    # Background whitening via Otsu
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    result = gray.copy()
    result[mask == 255] = 255

    # Darken text
    text_pixels = result[mask == 0].astype(np.int16)
    darken = {"light": 30, "medium": 50, "heavy": 70}[strength]
    result[mask == 0] = np.clip(text_pixels - darken, 0, 255).astype(np.uint8)

    # Sharpen
    sharp = {"light": 0.3, "medium": 0.4, "heavy": 0.5}[strength]
    result = gentle_sharpen(result, sharp)

    # Final contrast boost
    pil = Image.fromarray(result)
    boost = {"light": 1.3, "medium": 1.6, "heavy": 2.0}[strength]
    pil = ImageEnhance.Contrast(pil).enhance(boost)

    return np.array(pil)


def enhance_scan(img: np.ndarray) -> np.ndarray:
    """
    SCAN DE PAPEL - para fotos/scans de documentos impressos.
    Usa NLMeans (ideal para ruído de scanner) + adaptive threshold.
    """
    img = upscale(img, 2400)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # NLMeans para scans -- lida com ruído de scanner
    gray = smart_denoise(gray, "heavy", is_scan=True)

    # CLAHE
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)

    # Adaptive threshold -- OK para scans de papel
    thresh = cv2.adaptiveThreshold(
        gray, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 21, 5,
    )

    # Morphology
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    cleaned = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

    # Deskew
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

    return cleaned


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

class Mode(str, Enum):
    color = "color"
    bw = "bw"
    highcontrast = "highcontrast"
    scan = "scan"


class Strength(str, Enum):
    light = "light"
    medium = "medium"
    heavy = "heavy"


@app.post("/enhance")
async def enhance_image(
    file: UploadFile = File(...),
    mode: Mode = Query(default=Mode.color),
    strength: Strength = Query(default=Strength.medium),
):
    if file.content_type and file.content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Formato '{file.content_type}' nao suportado. "
                   f"Use PNG, JPEG, WebP ou BMP.",
        )

    contents = await file.read()

    if len(contents) > MAX_FILE_SIZE:
        size_mb = len(contents) / (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"Arquivo muito grande ({size_mb:.1f} MB). "
                   f"O limite e {MAX_FILE_SIZE // (1024 * 1024)} MB. "
                   f"Tente reduzir a resolucao ou recortar a imagem.",
        )

    if len(contents) == 0:
        raise HTTPException(
            status_code=422,
            detail="Arquivo vazio. Selecione uma imagem valida.",
        )

    img = bytes_to_cv2(contents)

    if mode == Mode.scan:
        result = enhance_scan(img)
    elif mode == Mode.bw:
        result = enhance_screenshot_bw(img, strength.value)
    elif mode == Mode.highcontrast:
        result = enhance_highcontrast(img, strength.value)
    else:
        result = enhance_screenshot(img, strength.value)

    if len(result.shape) == 2:
        out_h, out_w = result.shape
    else:
        out_h, out_w = result.shape[:2]

    _, buffer = cv2.imencode(".png", result)
    return StreamingResponse(
        io.BytesIO(buffer.tobytes()),
        media_type="image/png",
        headers={
            "Content-Disposition": "attachment; filename=enhanced.png",
            "X-Image-Width": str(out_w),
            "X-Image-Height": str(out_h),
            "X-Image-Mode": mode.value,
            "Access-Control-Expose-Headers": "X-Image-Width,X-Image-Height,X-Image-Mode",
        },
    )


@app.get("/health")
def health():
    return {"status": "ok"}
