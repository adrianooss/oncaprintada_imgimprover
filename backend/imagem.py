"""
O pipeline de imagem. Só funções puras: matriz entra, matriz sai.

A ideia central é REENTINTAR. Em vez de escurecer a imagem toda e tentar
proteger o fundo depois (gamma + CLAHE + máscaras, até a versão 2), aqui se
descobre primeiro o que é fundo e não se toca nele; só o traço muda:

    saída = fundo + ganho * (pixel - fundo)

O ganho é uma multiplicação, então o perfil do traço fica igual -- só a tinta
fica mais forte, como se o ERP tivesse escrito com cor mais escura. Ele é
calculado para o traço chegar a uma razão de contraste WCAG, e nunca é menor que
1: texto que já está bom sai como entrou.

Três garantias, todas com teste:
  G1  pixel de fundo sai com a cor exata com que entrou;
  G2  nenhum pixel sai fora da faixa dos vizinhos (sem halo, sem extremo novo);
  G3  ampliação nunca passa de 3x (R1).

Antes de mudar qualquer número aqui: `python -m bench.laboratorio`.
"""
from __future__ import annotations

import cv2
import numpy as np

AMPLIACAO_MAX = 3.0
LARGURA_ALVO = 2400
# Teto do resultado. Sem ele, um print estreito e muito alto (1000x40000) passava
# pela barreira de entrada e saía com 230 MP.
SAIDA_MAX_PIXELS = 32_000_000

# Contraste WCAG que o traço tem de alcançar, por intensidade.
# 4,5 = AA, 7 = AAA. "text" é mais brando: em editor, o cinza do comentário é
# hierarquia que o autor do tema escolheu.
CONTRASTE = {
    "color": {"light": 4.5, "medium": 7.0, "heavy": 12.0},
    "text": {"light": 4.5, "medium": 6.5, "heavy": 10.0},
    "bw": {"light": 7.0, "medium": 10.0, "heavy": 15.0},
}
GANHO_MAX = 6.0

_JANELA = 5        # fundo é tudo que cabe numa janela lisa deste tamanho
_ALCANCE = 40      # distância máxima para herdar o fundo do vizinho
_VIZINHANCA = 13   # altura da busca pela tinta mais forte: pega a letra inteira
_VIZINHANCA_X = 7  # e a largura, estreita: o "1" fino não divide régua com o "M"
_REGUA = 31        # reta deste tamanho para cima é linha de tabela, não letra
_FAIXA = 1024      # altura das faixas de processamento (limita memória)


# ---------------------------------------------------------------------------
# Luminosidade <-> contraste
# ---------------------------------------------------------------------------

def _y_de_l(L):
    """L* (0..100) -> luminância relativa (0..1)."""
    f = (L + 16.0) / 116.0
    return np.where(L > 8.0, f ** 3, L / 903.3)


def _l_de_y(Y):
    Y = np.clip(Y, 0.0, 1.0)
    return np.where(Y > 0.008856, 116.0 * np.cbrt(Y) - 16.0, 903.3 * Y)


def _lab(bgr8: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(bgr8.astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)


def _bgr(lab: np.ndarray) -> np.ndarray:
    """Em float e sem arredondar: quem chama decide quando perder precisão."""
    return np.clip(cv2.cvtColor(lab, cv2.COLOR_LAB2BGR), 0.0, 1.0) * 255.0


# ---------------------------------------------------------------------------
# O que é fundo
# ---------------------------------------------------------------------------

def _cobertura_lisa(bgr: np.ndarray, tolerancia: int) -> np.ndarray:
    """Pixels cobertos por alguma janela 5x5 praticamente constante."""
    k = np.ones((_JANELA, _JANELA), np.uint8)
    variacao = cv2.subtract(cv2.dilate(bgr, k), cv2.erode(bgr, k)).max(axis=2)
    lisa = (variacao <= tolerancia).astype(np.uint8)
    # Dilatar pela MESMA janela marca a janela inteira, não só o centro. É o que
    # faz a borda e a quina de uma caixa colorida saírem certas ao pixel.
    return cv2.dilate(lisa, k) > 0


def _estender_pela_cor(bgr: np.ndarray, fundo: np.ndarray) -> np.ndarray:
    """
    Cor contínua com o fundo é fundo, mesmo onde não cabe a janela 5x5.

    É o verde espremido entre o número e a borda numa etiqueta apertada. Sem
    isto ele herdava o branco de fora e o alto contraste virava borrão.
    """
    cor = bgr[..., 0].astype(np.int32) | (bgr[..., 1].astype(np.int32) << 8) | (
        bgr[..., 2].astype(np.int32) << 16)
    for _ in range(4):  # linha, coluna, linha, coluna: contorna a letra
        trechos = np.ones(cor.shape, np.int32)
        trechos[:, 1:] = cor[:, 1:] != cor[:, :-1]
        trechos = np.cumsum(trechos.ravel()).reshape(cor.shape) - 1
        tem = np.zeros(int(trechos[-1, -1]) + 1, bool)
        tem[trechos[fundo]] = True
        fundo = tem[trechos]
        cor, fundo = np.ascontiguousarray(cor.T), np.ascontiguousarray(fundo.T)
    return fundo


def achar_fundo(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray, bool]:
    """
    Separa fundo de traço. Devolve (mascara_de_fundo, cor_do_fundo, com_perda).

    Traço de letra tem 1 a 3 px; nenhuma janela 5x5 lisa cabe nele. Zebra, caixa
    de destaque e papel cabem de sobra. Quem não é fundo herda a cor do fundo
    mais próximo.
    """
    exata = _cobertura_lisa(bgr, 1)
    folgada = _cobertura_lisa(bgr, 6)
    # Print que passou por JPEG tem ruído em volta do texto: some a igualdade
    # exata e sobra a aproximada.
    com_perda = bool(folgada.mean() - exata.mean() > 0.02)
    fundo = folgada if com_perda else exata
    if not fundo.any() or fundo.all():
        return fundo, bgr.copy(), com_perda
    if not com_perda:
        fundo = _estender_pela_cor(bgr, fundo)

    _, rotulos = cv2.distanceTransformWithLabels(
        (~fundo).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    # Cada pixel de fundo tem um rótulo só seu; guarda onde ele fica.
    onde = np.zeros(rotulos.max() + 1, np.int64)
    planos = np.flatnonzero(fundo)
    onde[rotulos.ravel()[planos]] = planos
    cor = bgr.copy()
    traco = ~fundo
    cor[traco] = bgr.reshape(-1, 3)[onde[rotulos[traco]]]
    if com_perda:
        _corrigir_heranca(bgr, traco, cor)
    return fundo, cor, com_perda


def _corrigir_heranca(bgr: np.ndarray, traco: np.ndarray, cor: np.ndarray) -> None:
    """
    No JPEG, o verde em volta do número é ruidoso demais para ter janela lisa e
    herdava o BRANCO de fora da caixa: virava "tinta" e saía manchado de escuro.

    A letra ocupa menos da metade da vizinhança, então a mediana é o fundo dela.
    O vizinho mais próximo só vale para quem já é da cor dele. A mediana, porém,
    arredonda quina: ali o fundo certo vem de pixel em pixel, de quem está ao
    lado e já acertou.
    """
    mediana = cv2.medianBlur(bgr, 15)[traco]
    eu, perto = bgr[traco].astype(np.int16), cor[traco]
    d_perto = np.abs(eu - perto).max(axis=1)
    d_mediana = np.abs(eu - mediana).max(axis=1)
    troca = (d_perto > 24) | (d_perto > d_mediana)
    perto[troca] = mediana[troca]
    cor[traco] = perto

    h, w = traco.shape
    erro = np.abs(bgr.astype(np.int16) - cor).max(axis=2)
    for _ in range(12):  # mais que o raio de uma quina arredondada
        y, x = np.nonzero(traco & (erro > 12))
        eu, mudou = bgr[y, x].astype(np.int16), False
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            vizinho = cor[np.clip(y + dy, 0, h - 1), np.clip(x + dx, 0, w - 1)]
            d = np.abs(eu - vizinho).max(axis=1)
            melhor = d < erro[y, x] - 8
            if melhor.any():
                ym, xm = y[melhor], x[melhor]
                cor[ym, xm], erro[ym, xm], mudou = vizinho[melhor], d[melhor], True
        if not mudou:
            break


# ---------------------------------------------------------------------------
# Reentintar
# ---------------------------------------------------------------------------

def _reguas(tinta: np.ndarray, com_perda: bool = False) -> np.ndarray:
    """
    Linhas de tabela: retas mais longas que qualquer traço de letra.

    Saem da conta por dois motivos. Uma grade escura a 3 px do texto passava por
    "tinta forte da vizinhança" e a letra ao lado saía desbotada. E a régua em si
    não precisa de reforço: escurecê-la só carregaria a página.
    """
    # Grade clara (8 de L* sobre o papel) também é grade. Só no JPEG o corte
    # sobe, para o chuvisco não emendar em reta.
    ha = (np.abs(tinta) > (8.0 if com_perda else 2.0)).astype(np.uint8)

    def retas(forma, grossa):
        r = cv2.morphologyEx(ha, cv2.MORPH_OPEN, np.ones(forma, np.uint8))
        # Régua é fina. O chuvisco do JPEG junta uma palavra inteira num bloco
        # comprido e ALTO, que sem isto passava por linha de tabela.
        return r & ~cv2.morphologyEx(r, cv2.MORPH_OPEN, np.ones(grossa, np.uint8))

    return (retas((1, _REGUA), (4, 1)) | retas((_REGUA, 1), (1, 4))) > 0


def _perto_de_caixa(cor_fundo: np.ndarray) -> np.ndarray:
    """Até um bloco de JPEG (8 px) de onde o fundo muda de cor para valer."""
    k = np.ones((3, 3), np.uint8)
    degrau = cv2.absdiff(cv2.dilate(cor_fundo, k), cv2.erode(cor_fundo, k)).max(axis=2)
    return cv2.dilate((degrau > 60).astype(np.uint8), np.ones((17, 17), np.uint8)) > 0


def sem_reguas(bgr: np.ndarray) -> np.ndarray:
    """
    A mesma tela sem as linhas da tabela. Só para o OCR: o Tesseract toma uma
    grade escura por figura e pula o texto inteiro. Nunca vai para o usuário.
    """
    def faixa(f):
        fundo, cor, com_perda = achar_fundo(f)
        traco = ~fundo
        if fundo.mean() < 0.05 or not traco.any():
            return f
        mapa = np.zeros(f.shape[:2], np.float32)
        mapa[traco] = (_lab(f[traco][:, None]) - _lab(cor[traco][:, None]))[:, 0, 0]
        regua = _reguas(mapa, com_perda)
        limpa = f.copy()
        limpa[regua] = cor[regua]
        return limpa

    return _em_faixas(bgr, faixa)


def _reentintar_faixa(bgr: np.ndarray, alvo: float) -> np.ndarray:
    fundo, cor_fundo, com_perda = achar_fundo(bgr)
    saida = bgr.astype(np.float32)
    if fundo.mean() < 0.05 or fundo.all():
        return saida  # não é tela, ou não há traço: nada a fazer

    # Traço é 5 a 20% de um print. Só ele paga a conversão de cor; o fundo nem
    # é tocado, e é por isso que sai com o byte que entrou (G1).
    traco = ~fundo
    lab = _lab(bgr[traco][:, None])
    L, Lf = lab[:, 0, 0], _lab(cor_fundo[traco][:, None])[:, 0, 0]
    mapa = np.zeros(bgr.shape[:2], np.float32)
    mapa[traco] = L - Lf

    regua = _reguas(mapa, com_perda)
    mapa[regua] = 0

    # A tinta mais forte da vizinhança diz de que lado o texto está (escuro no
    # claro ou o contrário) e quanto falta para o alvo.
    k = np.ones((_VIZINHANCA, _VIZINHANCA_X), np.uint8)
    escura = -cv2.erode(mapa, k)[traco]
    clara = cv2.dilate(mapa, k)[traco]
    forte = np.maximum(np.maximum(escura, clara), 0.0)

    Yf = _y_de_l(Lf) + 0.05
    precisa = np.where(escura >= clara,
                       Lf - _l_de_y(Yf / alvo - 0.05),
                       _l_de_y(Yf * alvo - 0.05) - Lf)
    ganho = np.clip(precisa / np.maximum(forte, 1e-3), 1.0, GANHO_MAX)
    # Diferença fraca demais para ser letra (sombra, textura): fica como está.
    ganho[(forte < 6.0) | regua[traco]] = 1.0
    if com_perda:
        # Na borda de uma caixa o JPEG deixa um eco de até 11, que reforçado vira
        # ponto preto. Só ali o corte sobe: um "." de ERP tem essa mesma força, e
        # cortar na página inteira custou 14 de 466 valores lidos certos.
        eco = _perto_de_caixa(cor_fundo)[traco]
        ganho[eco] = 1.0 + (ganho[eco] - 1.0) * np.clip((forte[eco] - 11.0) / 7.0, 0.0, 1.0)
    # Suaviza de letra para letra. Média só sobre o traço: incluir o fundo
    # (ganho 1) puxaria para baixo justamente a letra fina e isolada.
    letra = traco & ~regua
    ganho_m = np.zeros(bgr.shape[:2], np.float32)
    ganho_m[traco] = ganho
    ganho_m[regua] = 0
    media = cv2.blur(ganho_m, (3, 7)) / np.maximum(cv2.blur(letra.astype(np.float32), (3, 7)), 1e-3)
    tinta = L - Lf
    # Só reforça o que está do mesmo lado que o texto. Com letra branca no verde,
    # um pixel mais ESCURO que o verde é sujeira: multiplicado, virava mancha.
    do_lado = np.where(escura >= clara, tinta < 0, tinta > 0)
    ganho = np.where(regua[traco] | ~do_lado, 1.0, media[traco])

    if com_perda:
        # O chuvisco do JPEG em volta da letra não pode ser multiplicado junto.
        # O corte é uma rampa, nunca um degrau, e olha a tinta da vizinhança: um
        # corte seco pixel a pixel roía o próprio traço e "88" saía falhado.
        apoio = cv2.GaussianBlur(np.abs(mapa), (0, 0), 0.8)[traco]
        peso = np.clip((apoio / np.maximum(forte, 1e-3) - 0.10) / 0.15, 0.0, 1.0)
        ganho = 1.0 + (ganho - 1.0) * peso
        # E o que é fraco e isolado é atenuado. Tinta firme não: lascava a borda
        # das caixas coloridas.
        firme = np.clip((np.abs(tinta) - 6.0) / 8.0, 0.0, 1.0)
        tinta = tinta * np.maximum(np.minimum(1.0, 0.35 + peso), firme)

    novo = lab.copy()
    novo[:, 0, 0] = np.clip(Lf + ganho * tinta, 0.0, 100.0)
    # Soma só a DIFERENÇA: converter ida e volta arredondaria quem não mudou.
    saida[traco] = np.clip(saida[traco] + (_bgr(novo) - _bgr(lab))[:, 0], 0.0, 255.0)
    return saida


def teve_perda(bgr: np.ndarray) -> bool:
    """O print passou por JPEG (WhatsApp, e-mail) antes de chegar aqui?"""
    amostra = bgr[:2 * _FAIXA]
    return bool(_cobertura_lisa(amostra, 6).mean() - _cobertura_lisa(amostra, 1).mean() > 0.02)


def _em_faixas(img: np.ndarray, func) -> np.ndarray:
    """Aplica `func` em faixas com sobra, para a memória não crescer com a altura."""
    h = img.shape[0]
    if h <= _FAIXA * 1.5:
        return func(img)
    saida, sobra = None, _ALCANCE + _VIZINHANCA
    for y in range(0, h, _FAIXA):
        a, b, fim = max(0, y - sobra), min(h, y + _FAIXA + sobra), min(h, y + _FAIXA)
        feito = func(img[a:b])
        if saida is None:
            saida = np.empty((h, *feito.shape[1:]), feito.dtype)
        saida[y:fim] = feito[y - a:fim - a]
    return saida


def reentintar(bgr: np.ndarray, alvo: float) -> np.ndarray:
    return _em_faixas(bgr, lambda f: _reentintar_faixa(f, alvo))


# ---------------------------------------------------------------------------
# Ampliar sem inventar
# ---------------------------------------------------------------------------

def escala_para(w: int, h: int) -> float:
    escala = min(LARGURA_ALVO / w, AMPLIACAO_MAX, (SAIDA_MAX_PIXELS / (w * h)) ** 0.5)
    # Ampliar 5% não ajuda ninguém a ler e reamostra o traço à toa.
    return escala if escala >= 1.15 else 1.0


def ampliar(img: np.ndarray, escala: float, nitidez: float = 1.0) -> np.ndarray:
    """
    Amplia e afia, preso à faixa dos vizinhos (G2).

    Lanczos e unsharp criam ondas claras e escuras junto das bordas -- é o halo.
    Aqui o resultado é cortado entre o menor e o maior valor dos pixels de
    origem em volta: a borda afia, mas nenhum valor novo aparece.
    """
    if img.ndim == 3:  # um canal por vez: a memória de pico cai a um terço
        return cv2.merge([ampliar(img[..., c], escala, nitidez) for c in range(img.shape[2])])
    img = img.astype(np.float32)
    k = np.ones((3, 3), np.uint8)
    baixo, alto = cv2.erode(img, k), cv2.dilate(img, k)
    if escala > 1.0:
        h, w = img.shape
        tam = (round(w * escala), round(h * escala))
        img = cv2.resize(img, tam, interpolation=cv2.INTER_LANCZOS4)
        baixo = cv2.resize(baixo, tam, interpolation=cv2.INTER_NEAREST)
        alto = cv2.resize(alto, tam, interpolation=cv2.INTER_NEAREST)
    if nitidez > 0:
        borrada = cv2.GaussianBlur(img, (0, 0), 0.45 * escala + 0.3)
        img = img + nitidez * (img - borrada)
    return np.clip(np.rint(np.clip(img, baixo, alto)), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Modos
# ---------------------------------------------------------------------------

def _preparar(bgr: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Devolve (imagem, escala, nitidez) já descontado o estrago do JPEG."""
    escala = escala_para(bgr.shape[1], bgr.shape[0])
    if not teve_perda(bgr):
        return bgr, escala, 1.0
    # A bilateral alisa o bloco 8x8 sem atravessar a borda da letra; o desfoque
    # mínimo junta o que sobrou de grão DENTRO do traço. Medido com Tesseract em
    # 672 valores: algarismo trocado caiu de 17 para 4. Alisar menos piora muito.
    # Só quando há o que alisar: num print limpo, isto só tiraria nitidez.
    lisa = cv2.GaussianBlur(cv2.bilateralFilter(bgr, 5, 30, 1.5), (0, 0), 0.5)
    return lisa, escala, 0.6


def modo_tela(bgr: np.ndarray, modo: str, intensidade: str) -> tuple[np.ndarray, float]:
    """Colorido e Texto/Código: a mesma operação, com alvos diferentes."""
    bgr, escala, nitidez = _preparar(bgr)
    # O traço de 1 px perde um pouco de pico ao ser ampliado; mira acima.
    alvo = CONTRASTE[modo][intensidade] * 1.2
    if escala > 1.0:
        return ampliar(reentintar(bgr, alvo), escala, nitidez), escala
    # Sem ampliar, a imagem pode ter 40 MP: vai do byte ao byte em cada faixa,
    # sem nunca ter a versão em ponto flutuante inteira na memória.
    return _em_faixas(bgr, lambda f: ampliar(_reentintar_faixa(f, alvo), 1.0, nitidez)), escala


def modo_pb(bgr: np.ndarray, intensidade: str) -> tuple[np.ndarray, float]:
    """Tons de cinza: a zebra e as caixas continuam lá, só sem cor."""
    bgr, escala, nitidez = _preparar(bgr)
    cinza = cv2.cvtColor(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    pronto = reentintar(cinza, CONTRASTE["bw"][intensidade] * 1.2)[..., 0]
    return ampliar(pronto, escala, nitidez), escala


def modo_alto_contraste(bgr: np.ndarray, intensidade: str) -> tuple[np.ndarray, float]:
    """
    Tinta preta em papel branco, qualquer que fosse a cor de origem.

    Texto branco em caixa verde também vira preto no branco. A diferença é
    medida em cor, não só em luz: vermelho sobre verde de mesmo brilho, que some
    para quem não distingue as duas, aqui aparece.
    """
    bgr, escala, nitidez = _preparar(bgr)
    peso = {"light": 1.0, "medium": 0.8, "heavy": 0.6}[intensidade]
    k = np.ones((_VIZINHANCA, _VIZINHANCA), np.uint8)

    def faixa(f):
        fundo, cor_fundo, com_perda = achar_fundo(f)
        tinta = np.zeros(f.shape[:2], np.float32)
        if not fundo.all():
            t = ~fundo
            tinta[t] = np.linalg.norm(_lab(f[t][:, None]) - _lab(cor_fundo[t][:, None]), axis=2)[:, 0]
        # 18 é o cinza #ccc no branco: mais fraco que isso não é letra, e
        # normalizar pelo próprio máximo faria preto do chuvisco.
        regua = _reguas(tinta, com_perda)
        forte = cv2.blur(cv2.dilate(np.where(regua, 0, tinta), k), (7, 7))
        forte[regua] = 0
        return 255.0 * (1.0 - np.clip(tinta / np.maximum(forte, 18.0), 0.0, 1.0) ** peso)

    saida = _em_faixas(bgr, faixa)
    return ampliar(saida, escala, nitidez), escala


def modo_papel(bgr: np.ndarray) -> tuple[np.ndarray, float, float | None]:
    """
    Foto ou scan: tira a sombra, endireita, deixa o papel branco.

    A borda da letra continua suave. Binarizar (preto OU branco) serrilhava o
    traço e juntava o miolo do 6 e do 8.
    """
    h, w = bgr.shape[:2]
    escala = escala_para(w, h)
    cinza = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    # Sombra: o que sobra quando se apaga toda a letra. Em miniatura, porque
    # iluminação varia devagar.
    f = max(1, round(min(h, w) / 300))
    mini = cv2.resize(cinza, (max(1, w // f), max(1, h // f)), interpolation=cv2.INTER_AREA)
    lado = max(15, min(mini.shape) // 8) | 1
    papel = cv2.morphologyEx(cv2.medianBlur(mini, 3), cv2.MORPH_CLOSE,
                             np.ones((lado, lado), np.uint8))
    papel = cv2.GaussianBlur(papel.astype(np.float32), (0, 0), lado / 3)
    papel = np.maximum(cv2.resize(papel, (w, h), interpolation=cv2.INTER_LINEAR), 1.0)
    plano = np.clip(cinza / papel, 0.0, 1.0)

    # Quanto de grão há no papel (desvio robusto do resíduo fino).
    residuo = plano - cv2.GaussianBlur(plano, (0, 0), 1.0)
    grao = 1.4826 * float(np.median(np.abs(residuo)))
    plano8 = np.rint(plano * 255).astype(np.uint8)
    if grao > 0.004:
        plano8 = cv2.fastNlMeansDenoising(plano8, None, float(np.clip(grao * 255 * 1.6, 3, 14)), 5, 15)

    limiar, binaria = cv2.threshold(plano8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    angulo = estimar_inclinacao(binaria)

    # Amplia e gira numa interpolação só: duas borrariam duas vezes.
    W, H = round(w * escala), round(h * escala)
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angulo or 0.0, escala)
    M[0, 2] += W / 2 - w / 2
    M[1, 2] += H / 2 - h / 2
    grande = cv2.warpAffine(plano8, M, (W, H), flags=cv2.INTER_LANCZOS4,
                            borderMode=cv2.BORDER_CONSTANT, borderValue=255).astype(np.float32)

    # Rampa em volta do limiar: papel vira branco, miolo vira preto, borda fica.
    folga = max(20.0, (255.0 - limiar) * 0.55)
    saida = (grande - (limiar - folga)) / (2 * folga) * 255.0
    return np.clip(np.rint(saida), 0, 255).astype(np.uint8), escala, angulo


def estimar_inclinacao(binaria: np.ndarray) -> float | None:
    """
    Inclinação do papel pelas linhas longas, ou None sem confiança.

    Hough, só linhas quase horizontais, mediana, e metade delas tem de concordar
    dentro de 1 grau. Sem consenso, não gira: endireitar errado é pior que
    deixar torto. O sinal importa -- invertido, dobra a inclinação.
    """
    bordas = cv2.Canny(binaria, 50, 150, apertureSize=3)
    largura = binaria.shape[1]
    linhas = cv2.HoughLinesP(bordas, 1, np.pi / 360, threshold=100,
                             minLineLength=max(80, largura // 6), maxLineGap=12)
    if linhas is None or len(linhas) < 8:
        return None
    # O OpenCV devolve (N,1,4) ou (N,4) conforme a versão.
    x1, y1, x2, y2 = np.asarray(linhas, np.float64).reshape(-1, 4).T
    angulos = np.degrees(np.arctan2(y2 - y1, x2 - x1))
    angulos = angulos[np.abs(angulos) <= 15.0]
    if len(angulos) < 8:
        return None
    mediana = float(np.median(angulos))
    if float(np.mean(np.abs(angulos - mediana) < 1.0)) < 0.5 or abs(mediana) < 0.3:
        return None
    return mediana


def analyze_input_quality(img: np.ndarray) -> dict:
    """
    Mede a qualidade do print que chegou.

    Retorna dict com:
    - score: 0.0 (pessima) a 1.0 (excelente)
    - suggested_strength: sempre "medium". A adaptação acontece em cada pedaço de
      texto, pelo ganho: o que já está bom não muda, o que está fraco sobe até AAA
    - warnings: CÓDIGOS (imagem_minuscula, imagem_pequena); a interface traduz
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
        warnings.append("imagem_minuscula")
    elif pixel_count < 200_000:  # ~450x450 ou menor
        dim_score = 0.35
        warnings.append("imagem_pequena")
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

    return {
        "score": score,
        "suggested_strength": "medium",
        "warnings": warnings,
        "details": details,
    }


def detect_mode(img: np.ndarray) -> tuple[str, str, float | None]:
    """
    Escolhe o pipeline olhando a imagem. Retorna (modo, codigo_do_motivo, sinal).

    O motivo sai como CÓDIGO, não como frase: a interface tem três idiomas e
    quem monta o texto é ela. Devolver prosa em português aqui faria o usuário
    em inglês ler metade da tela no idioma errado -- foi o que aconteceu antes
    de esta assinatura mudar.

    Escolhe apenas entre "color", "text" e "scan". NUNCA escolhe "bw" nem
    "highcontrast": esses dois DESCARTAM informação -- cor com significado
    (verde=conferido, vermelho=glosado) e tons intermediários. Descartar
    informação de uma prova documental é decisão do humano, não de heurística.

    Os dois sinais:

    - `plano`: fração de pixels em região localmente lisa. Uma tela renderizada
      tem grandes áreas de cor exata; uma foto ou scan tem ruído de sensor e
      textura de papel em todo pixel. É o discriminador mais confiável entre
      captura de tela e captura de papel.
    - `escuro`: fração de pixels escuros somada à moda do histograma. Editor de
      código, terminal e log têm fundo escuro dominante.
    """
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = gray.astype(np.float32)

    # Desvio-padrão local em janela 5x5, via box filter (mesma técnica da
    # máscara de fundo, para não introduzir outro custo de convolução).
    media = cv2.blur(g, (5, 5))
    media_sq = cv2.blur(g * g, (5, 5))
    variancia = np.maximum(media_sq - media * media, 0.0)
    plano = float((variancia < 1.0).mean())

    hist = cv2.calcHist([gray], [0], None, [256], [0, 256]).ravel()
    moda = int(np.argmax(hist))
    escuro = float((gray < 100).mean())

    # 1. Papel: nada de regiões lisas. Exige margem folgada -- errar para o lado
    # do "scan" binariza um screenshot colorido e destrói o destaque.
    if plano < 0.12:
        return "scan", "papel", round(plano * 100, 1)

    # 2. Editor / terminal: fundo escuro dominante.
    if moda < 100 and escuro > 0.5:
        return "text", "editor", round(escuro * 100, 1)

    # 3. Padrão: preserva tudo.
    return "color", "tela", None


def processar(bgr: np.ndarray, modo: str, intensidade: str) -> tuple[np.ndarray, float]:
    """Porta de entrada: modo já resolvido (sem "auto")."""
    if modo == "scan":
        return modo_papel(bgr)[:2]
    if modo == "bw":
        return modo_pb(bgr, intensidade)
    if modo == "highcontrast":
        return modo_alto_contraste(bgr, intensidade)
    return modo_tela(bgr, modo, intensidade)
