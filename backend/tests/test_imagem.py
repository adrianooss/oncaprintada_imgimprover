"""
O que o pipeline garante, e o piso de qualidade que ele não pode furar.

As garantias G1, G2 e G3 estão descritas em imagem.py. O piso vem do laboratório
(bench/laboratorio.py): se uma mudança piorar o texto típico de ERP, quebra aqui.
"""
import os
import sys

import cv2
import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import imagem  # noqa: E402
from bench import laboratorio as lab  # noqa: E402

CASOS = {c.nome: c for c in lab.casos()}


@pytest.fixture(scope="module")
def erp():
    return CASOS["erp_cinza"].entrada()


# --- G1: fundo intocado -----------------------------------------------------

@pytest.mark.parametrize("nome", ["erp_cinza", "erp_delphi", "editor_escuro"])
def test_g1_fundo_sai_com_a_cor_exata(nome):
    """
    Regressão: gamma + CLAHE deixavam a zebra #f3f6fa cinza e manchada (dE 5,5),
    com a "máscara de proteção" ligada. Cor de fundo em ERP é informação.
    """
    caso = CASOS[nome]
    entrada = caso.entrada()
    saida = imagem.reentintar(entrada, 7.0)
    fundo, _, _ = imagem.achar_fundo(entrada)
    assert fundo.mean() > 0.5
    assert np.array_equal(saida[fundo], entrada[fundo].astype(np.float32))


def test_g1_borda_e_quina_de_destaque_nao_ganham_contorno():
    """Regressão: caixa verde saía com halo branco em volta."""
    img = np.full((80, 200, 3), 255, np.uint8)
    img[20:60, 40:160] = (50, 125, 46)
    img[25:55, 100:150] = (170, 242, 255)
    assert np.array_equal(imagem.reentintar(img, 7.0), img.astype(np.float32))


# --- G2: nada fora da faixa dos vizinhos ------------------------------------

@pytest.mark.parametrize("escala", [1.0, 2.45, 3.0])
def test_g2_ampliar_nao_cria_valor_novo(escala):
    rng = np.random.default_rng(1)
    img = rng.integers(60, 200, (40, 50, 3), dtype=np.uint8)
    saida = imagem.ampliar(img, escala, 1.0)
    k = np.ones((3, 3), np.uint8)
    tam = saida.shape[1::-1]
    baixo = cv2.resize(cv2.erode(img, k), tam, interpolation=cv2.INTER_NEAREST)
    alto = cv2.resize(cv2.dilate(img, k), tam, interpolation=cv2.INTER_NEAREST)
    assert (saida >= baixo).all() and (saida <= alto).all()


# --- G3: tetos ---------------------------------------------------------------

@pytest.mark.parametrize("w,h", [(100, 50), (700, 400), (980, 340), (1000, 40000),
                                 (2300, 900), (7000, 5000)])
def test_g3_ampliacao_tem_teto(w, h):
    """
    Regressão dupla: a doc dizia 3x e o código ia até 4x; e um print de
    1000x40000 (que passa na barreira de entrada) saía com 230 MP.
    """
    e = imagem.escala_para(w, h)
    assert 1.0 <= e <= 3.0
    assert e == 1.0 or w * h * e * e <= imagem.SAIDA_MAX_PIXELS * 1.001


# --- traço -------------------------------------------------------------------

def test_texto_fraco_chega_a_aaa():
    caso = CASOS["erp_cinza"]
    saida, _ = imagem.processar(caso.entrada(), "color", "medium")
    # Cada fonte tem seu piso: o traço da DejaVu (Linux, CI) sai em 6,48.
    piso = 6.5 if lab.fonte(13).getname()[0] == "Arial" else 6.4
    assert lab.medir(caso, saida)["contraste"] >= piso


def test_texto_que_ja_esta_bom_nao_piora():
    caso = CASOS["erp_ja_bom"]
    entrada = caso.entrada()
    saida, _ = imagem.processar(entrada, "color", "light")
    so_ampliada = cv2.resize(entrada, saida.shape[1::-1], interpolation=cv2.INTER_CUBIC)
    assert lab.medir(caso, saida)["contraste"] >= lab.medir(caso, so_ampliada)["contraste"]


def test_intensidade_maior_da_contraste_maior(erp):
    c = [lab.medir(CASOS["erp_cinza"], imagem.processar(erp, "color", i)[0])["contraste"]
         for i in ("light", "medium", "heavy")]
    assert c[0] < c[1] < c[2]


def test_cor_do_traco_mantem_o_matiz():
    """R2: vermelho de "glosado" fica mais escuro, não vira laranja nem marrom."""
    img = np.full((60, 200, 3), 255, np.uint8)
    img[28:30, 90:110] = (80, 90, 214)
    antes = cv2.cvtColor(np.float32([[[80, 90, 214]]]) / 255, cv2.COLOR_BGR2LAB)[0, 0]
    pior = imagem.reentintar(img, 7.0)[28, 100]
    depois = cv2.cvtColor(np.float32([[pior]]) / 255, cv2.COLOR_BGR2LAB)[0, 0]
    assert depois[0] < antes[0] - 5
    angulo = lambda c: np.degrees(np.arctan2(c[2], c[1]))  # noqa: E731
    assert abs(angulo(depois) - angulo(antes)) < 6


def test_texto_branco_em_caixa_verde_sobrevive_no_alto_contraste():
    """
    Regressão: o valor "conferido" saía roído, quase ilegível, justo no modo de
    acessibilidade, porque Otsu decide preto/branco pela imagem inteira.
    """
    caso = CASOS["erp_cinza"]
    saida, _ = imagem.processar(caso.entrada(), "highcontrast", "medium")
    r = lab.medir(caso, saida)
    assert r["digitos"] == 100.0 and r["margem"] > 0.1
    s = saida.shape[1] / caso.largura
    x0, y0, x1, y1, *_ = next(c for c in caso.caixas if c[4] == (46, 125, 50))
    miolo = saida[round(y0 * s) + 6:round(y1 * s) - 6, round(x0 * s) + 6:round(x1 * s) - 6]
    assert np.median(miolo) > 250, "a caixa vira papel branco"
    assert miolo.min() < 40, "e o número vira tinta preta"


def test_jpeg_nao_roi_o_traco():
    """
    Cicatriz desta própria reescrita: a primeira limpeza de chuvisco cortava
    pixel a pixel e "88.004,12" saía falhado.
    """
    caso = CASOS["erp_jpeg"]
    entrada = caso.entrada()
    assert imagem.teve_perda(entrada) and not imagem.teve_perda(CASOS["erp_cinza"].entrada())
    r = lab.medir(caso, imagem.processar(entrada, "color", "medium")[0])
    assert r["digitos"] == 100.0 and r["margem"] > 0.08 and r["contraste"] > 4.0


def test_grade_escura_nao_desbota_a_letra_vizinha():
    """
    Cicatriz: a grade a 3 px do texto contava como "tinta forte" e a letra ao
    lado ficava sem reforço (contraste 4,3 em vez de 6,5).
    """
    caso = CASOS["erp_grade"]
    r = lab.medir(caso, imagem.processar(caso.entrada(), "color", "medium")[0])
    assert r["contraste"] > 5.5 and r["digitos"] == 100.0


@pytest.mark.parametrize("nome", ["erp_delphi", "erp_grade"])
def test_linha_da_tabela_sai_com_a_cor_que_entrou(nome):
    """
    Cicatriz: a grade CLARA não era reconhecida como régua, ganhava reforço de
    texto e saía quase preta -- a tela virava grade e o OCR não lia nada.
    """
    caso = CASOS[nome]
    saida, s = imagem.processar(caso.entrada(), "color", "medium")
    y = round((40 + caso.passo) * s) + 1
    linha = saida[y, round(60 * s):round(120 * s)].astype(int)
    assert np.abs(linha - np.array(caso.grade[::-1])).max() <= 12


@pytest.mark.parametrize("qualidade", [55, 60, 75])
def test_caixa_colorida_em_jpeg_nao_sai_manchada(qualidade):
    """
    Cicatriz: o verde ruidoso perto do número herdava o branco de fora como
    fundo e era escurecido em manchas (30 níveis abaixo do verde original). O
    primeiro conserto deixou triângulos escuros nas quinas; só a tela mostrou.
    """
    caso = CASOS["erp_cinza"]
    jpg = cv2.imencode(".jpg", caso.entrada(), [cv2.IMWRITE_JPEG_QUALITY, qualidade])[1]
    entrada = cv2.imdecode(jpg, cv2.IMREAD_COLOR)
    saida, s = imagem.processar(entrada, "color", "medium")
    x0, y0, x1, y1, cor, _ = next(c for c in caso.caixas if c[4] == (46, 125, 50))
    for x, y in ((x0, y0), (x1 - 6, y0), (x0, y1 - 6), (x1 - 6, y1 - 6)):
        antes = np.median(entrada[y:y + 6, x:x + 6, 1])
        depois = np.median(saida[round(y * s):round((y + 6) * s), round(x * s):round((x + 6) * s), 1])
        assert depois > antes - 8, "quina escurecida"
    miolo = saida[round(y0 * s) + 8:round(y1 * s) - 8, round(x0 * s) + 8:round(x1 * s) - 8]
    # O verde nunca escurece: só a letra, que aqui é branca, pode mudar.
    assert np.percentile(miolo[..., 1], 2) > cor[1] - 14


def test_ponto_fraco_em_jpeg_e_reforcado_longe_de_caixa():
    """
    Cicatriz: para limpar a quina das caixas, o corte de tinta fraca subiu na
    página toda. Testes e laboratório ficaram verdes e o Tesseract passou a errar
    14 valores a mais, porque o ponto de milhar tem a mesma força do eco.
    """
    caso = CASOS["erp_cinza"]
    jpg = cv2.imencode(".jpg", caso.entrada(), [cv2.IMWRITE_JPEG_QUALITY, 60])[1]
    entrada = cv2.imdecode(jpg, cv2.IMREAD_COLOR)
    entrada[10:30, 400:500] = 255
    entrada[20:22, 450:452] = 220  # um ponto isolado, 12 de L* abaixo do papel
    assert imagem.teve_perda(entrada)
    saida = imagem.reentintar(entrada, 7.0)
    assert saida[20:22, 450:452].max() < 130, "o ponto ficou fraco"


def test_chuvisco_de_jpeg_nao_e_regua_de_tabela():
    """Cicatriz: palavra inteira virava "linha" e os dígitos caíam para 93%."""
    entrada = CASOS["erp_jpeg"].entrada()
    fundo, cor, _ = imagem.achar_fundo(entrada)
    tinta = np.where(fundo, 0, imagem._lab(entrada)[..., 0] - imagem._lab(cor)[..., 0])
    assert imagem._reguas(tinta, com_perda=True).mean() < 0.01


def test_etiqueta_apertada_no_alto_contraste():
    """Cicatriz: o verde espremido entre número e borda herdava o branco de fora."""
    caso = CASOS["erp_grade"]
    saida, _ = imagem.processar(caso.entrada(), "highcontrast", "medium")
    r = lab.medir(caso, saida)
    assert r["digitos"] == 100.0 and r["margem"] > 0.06
    s = saida.shape[1] / caso.largura
    x0, y0, x1, y1, *_ = next(c for c in caso.caixas if c[4] == (46, 125, 50))
    miolo = saida[round(y0 * s) + 5:round(y1 * s) - 5, round(x0 * s) + 5:round(x1 * s) - 5]
    assert (miolo > 250).mean() > 0.7, "sobrou borrão preto em volta do número"


# --- papel -------------------------------------------------------------------

def test_papel_tira_a_sombra_e_endireita():
    entrada = CASOS["papel_foto"].entrada()
    h, w = entrada.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), 2.5, 1)
    torto = cv2.warpAffine(entrada, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
    saida, _, angulo = imagem.modo_papel(torto)
    assert abs(angulo + 2.5) < 0.4
    assert np.percentile(saida, 50) == 255 and saida.min() < 20
    assert imagem.modo_papel(entrada)[2] is None, "documento reto não gira"


# --- processamento em faixas -------------------------------------------------

@pytest.mark.parametrize("modo", ["color", "highcontrast"])
def test_faixas_dao_o_mesmo_resultado_que_a_imagem_inteira(modo, monkeypatch):
    """Emenda visível entre faixas seria uma linha falsa atravessando o documento."""
    pilha = np.vstack([CASOS["erp_largo"].entrada()] * 5)
    monkeypatch.setattr(imagem, "_FAIXA", 10 ** 6)
    inteira, _ = imagem.processar(pilha, modo, "medium")
    monkeypatch.setattr(imagem, "_FAIXA", 500)
    em_faixas, _ = imagem.processar(pilha, modo, "medium")
    assert np.abs(inteira.astype(int) - em_faixas).max() <= 1


def test_mesma_entrada_mesma_saida(erp):
    a, _ = imagem.processar(erp, "color", "medium")
    b, _ = imagem.processar(erp, "color", "medium")
    assert np.array_equal(a, b)


@pytest.mark.parametrize("modo", ["color", "text", "bw", "highcontrast", "scan"])
@pytest.mark.parametrize("img", [
    np.full((1, 1, 3), 128, np.uint8),
    np.full((3, 900, 3), 255, np.uint8),
    np.zeros((60, 60, 3), np.uint8),
    np.random.default_rng(0).integers(0, 255, (90, 120, 3), dtype=np.uint8),
], ids=["1x1", "tira", "preta", "ruido"])
def test_entrada_esquisita_nao_derruba(modo, img):
    saida, escala = imagem.processar(img, modo, "medium")
    assert saida.dtype == np.uint8 and saida.shape[0] >= img.shape[0] and escala >= 1
