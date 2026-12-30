"""
Laboratório de imagem do Onça Printada.

Responde com número à pergunta "ficou melhor?". Cada caso é desenhado aqui, então
o gabarito é conhecido: onde está cada dígito, qual é a cor exata do fundo, onde
fica cada destaque. Nada depende de olho nem de OCR.

    python -m bench.laboratorio                    # tabela
    python -m bench.laboratorio --json saida.json  # para comparar depois
    python -m bench.laboratorio --contra base.json # diferença contra uma medição
    python -m bench.laboratorio --imagens pasta    # grava antes/depois

O que cada medida quer dizer (e o que é bom):

    digitos   % de algarismos cuja forma ainda é a do algarismo certo   -> 100
    margem    folga entre o algarismo certo e o segundo mais parecido   -> maior
    contraste razão WCAG do texto, no pior decil dos campos             -> >= 4,5
    fundo     desvio de cor (dE) do fundo que devia ficar igual, p95    -> 0
    destaque  desvio de cor (dE) das caixas coloridas, p95              -> 0
    halo      % da vizinhança do texto mais clara que o próprio fundo   -> 0
    traco     área do traço contra a do gabarito (1 = igual)            -> 1

LIMITE: é corpus sintético. Prova que uma mudança não piora o que se sabe medir;
não substitui conferir com um print real de ERP.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import time
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DIGITOS = "0123456789"
LINHAS = [
    ("1.1.1.01", "CAIXA E EQUIVALENTES", "12.480,55"),
    ("1.1.2.03", "CRÉDITOS A RECEBER", "230.117,96"),
    ("2.1.1.01", "FORNECEDORES", "88.004,12"),
    ("2.1.3.05", "RESTOS A PAGAR", "54.960,38"),
    ("3.3.9.03", "DESPESAS DE PESSOAL", "413.775,38"),
    ("4.1.1.02", "RECEITA TRIBUTÁRIA", "905.226,17"),
    ("5.2.2.01", "EMPENHOS LIQUIDADOS", "377.419,66"),
    ("6.2.1.01", "DISPONIBILIDADE", "101.988,43"),
]


def fonte(px: float, mono: bool = False):
    """
    Arial e Consolas no Windows; DejaVu no Linux e no CI.

    A Liberation, irmã da Arial, não serve de gabarito: em 11 a 13 px o "6" e o
    "5" dela empatam já no original, e a régua acusa erro sem pipeline nenhum.
    """
    nomes = ["consola.ttf", "DejaVuSansMono.ttf"] if mono else ["arial.ttf", "DejaVuSans.ttf"]
    for nome in nomes:
        try:
            return ImageFont.truetype(nome, px)
        except OSError:
            continue
    return ImageFont.load_default(px)


def posicoes(texto: str, x: float, px: float, mono: bool) -> list[float]:
    """
    X de cada letra, em pixel inteiro da tela, como o ERP desenha.

    Desenhar a palavra inteira de uma vez não serve: o avanço em 13 px é
    arredondado e o de 32 px não, então o gabarito ampliado desalinha letra a
    letra e a régua acusa erro onde não há.
    """
    grande = fonte(px * 16, mono)
    return [round(x + grande.getlength(texto[:i]) / 16) for i in range(len(texto))]


@dataclass
class Campo:
    texto: str
    x: float
    y: float
    cor: tuple
    fundo: tuple
    numerico: bool = False


@dataclass
class Caso:
    nome: str
    modo: str = "auto"
    largura: int = 980
    passo: int = 38
    px: float = 13
    mono: bool = False
    papel: tuple = (255, 255, 255)
    zebra: tuple | None = (243, 246, 250)
    tinta: tuple = (160, 168, 176)
    destaques: bool = True
    grade: tuple | None = None
    folga: int = 6            # respiro entre a caixa de destaque e a linha
    degradar: str = ""
    campos: list = field(default_factory=list)
    caixas: list = field(default_factory=list)

    @property
    def altura(self):
        return 48 + self.passo * len(LINHAS) + 12

    def montar(self):
        self.campos, self.caixas = [], []
        L = self.largura
        for i, (conta, nome, valor) in enumerate(LINHAS):
            topo = 40 + i * self.passo
            fundo = self.zebra if (self.zebra and i % 2) else self.papel
            if fundo is self.zebra:
                self.caixas.append((8, topo, L - 8, topo + self.passo, self.zebra, False))
            y = topo + (self.passo - self.px) / 2 - 1
            cor, fundo_valor = self.tinta, fundo
            if self.destaques and i == 1:      # conferido: branco sobre verde
                cor, fundo_valor = (255, 255, 255), (46, 125, 50)
            elif self.destaques and i == 4:    # pendente: sobre amarelo
                cor, fundo_valor = (120, 110, 60), (255, 242, 170)
            elif self.destaques and i == 6:    # glosado: texto vermelho
                cor = (214, 90, 80)
            if fundo_valor != fundo:
                self.caixas.append((L - 190, topo + self.folga, L - 24, topo + self.passo - self.folga,
                                    fundo_valor, True))
            self.campos += [
                Campo(conta, 22, y, self.tinta, fundo, True),
                Campo(nome, 140, y, self.tinta, fundo),
                Campo(valor, L - 180, y, cor, fundo_valor, True),
            ]
        return self

    def desenhar(self, s: float = 1.0, texto: bool = True, preto: bool = False):
        """Desenha na escala `s`. `preto` usa tinta cheia: é o gabarito de forma."""
        im = Image.new("RGB", (round(self.largura * s), round(self.altura * s)), self.papel)
        d = ImageDraw.Draw(im)
        for x0, y0, x1, y1, cor, _ in self.caixas:
            d.rectangle([round(x0 * s), round(y0 * s), round(x1 * s) - 1, round(y1 * s) - 1],
                        fill=cor)
        if self.grade:
            for i in range(len(LINHAS) + 1):
                y = round((40 + i * self.passo) * s)
                esp = max(1, round(s))
                d.line([round(8 * s), y, round((self.largura - 8) * s), y], fill=self.grade, width=esp)
            for x in (8, 134, self.largura - 194, self.largura - 9):
                d.line([round(x * s), round(40 * s), round(x * s),
                        round((40 + len(LINHAS) * self.passo) * s)], fill=self.grade, width=max(1, round(s)))
        if texto:
            f = fonte(self.px * s, self.mono)
            for c in self.campos:
                for x, ch in zip(posicoes(c.texto, c.x, self.px, self.mono), c.texto):
                    d.text((x * s, c.y * s), ch, font=f, fill=(0, 0, 0) if preto else c.cor)
        return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)

    def entrada(self):
        im = self.desenhar()
        if self.degradar == "jpeg":
            _, buf = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 55])
            im = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        elif self.degradar == "papel":
            h, w = im.shape[:2]
            luz = np.linspace(0.62, 1.0, w)[None, :, None] * np.linspace(1.0, 0.86, h)[:, None, None]
            ruido = np.random.default_rng(7).normal(0, 5, im.shape)
            im = cv2.GaussianBlur(im, (0, 0), 0.7).astype(np.float64) * luz + ruido
            im = np.clip(im, 0, 255).astype(np.uint8)
        return im


def casos() -> list[Caso]:
    return [c.montar() for c in (
        Caso("erp_cinza"),
        Caso("erp_miudo", px=11, passo=30, largura=860),
        Caso("erp_jpeg", degradar="jpeg"),
        Caso("erp_ja_bom", tinta=(25, 28, 32)),
        Caso("erp_delphi", papel=(212, 208, 200), zebra=None, tinta=(110, 108, 104),
             grade=(190, 186, 178)),
        # Grade escura a poucos pixels de texto fraco, linhas apertadas.
        Caso("erp_grade", px=12, passo=20, folga=2, grade=(70, 74, 80), zebra=None),
        Caso("erp_largo", largura=2500, passo=44, px=16),
        Caso("editor_escuro", papel=(30, 30, 30), zebra=(38, 40, 44), tinta=(130, 134, 138),
             mono=True, destaques=False),
        Caso("csv_claro", modo="text", zebra=None, tinta=(90, 95, 100), mono=True,
             destaques=False),
        Caso("papel_foto", modo="scan", zebra=None, tinta=(70, 70, 74), px=17, passo=44,
             destaques=False, degradar="papel"),
    )]


# --- medidas ----------------------------------------------------------------

def _lab(bgr):
    return cv2.cvtColor(bgr.astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)


def _luminancia(bgr):
    c = bgr.astype(np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return c[..., 2] * 0.2126 + c[..., 1] * 0.7152 + c[..., 0] * 0.0722


def _ncc(a, b):
    a, b = a - a.mean(), b - b.mean()
    n = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / n) if n > 1e-6 else 0.0


def medir(caso: Caso, saida: np.ndarray) -> dict:
    if saida.ndim == 2:
        saida = cv2.cvtColor(saida, cv2.COLOR_GRAY2BGR)
    h, w = saida.shape[:2]
    s = w / caso.largura
    sem_texto = cv2.resize(caso.desenhar(s, texto=False), (w, h), interpolation=cv2.INTER_NEAREST)
    gabarito = cv2.resize(caso.desenhar(s, preto=True), (w, h), interpolation=cv2.INTER_AREA)
    tinta_gab = np.abs(_lab(gabarito)[..., 0] - _lab(sem_texto)[..., 0])
    lab, lab_fundo = _lab(saida), _lab(sem_texto)
    lum = _luminancia(saida)
    f = fonte(caso.px * s, caso.mono)

    perto = cv2.dilate((tinta_gab > 4).astype(np.uint8), np.ones((3, 3), np.uint8),
                       iterations=max(2, round(3 * s))) > 0
    borda = cv2.dilate((cv2.morphologyEx(sem_texto, cv2.MORPH_GRADIENT,
                                         np.ones((3, 3), np.uint8)).max(axis=2) > 0)
                       .astype(np.uint8), np.ones((3, 3), np.uint8), iterations=max(2, round(3 * s))) > 0
    limpo = ~perto & ~borda
    dE = np.linalg.norm(lab - lab_fundo, axis=2)

    em_destaque = np.zeros((h, w), bool)
    for x0, y0, x1, y1, _, destaque in caso.caixas:
        if destaque:
            em_destaque[round(y0 * s):round(y1 * s), round(x0 * s):round(x1 * s)] = True

    contrastes, halos, tracos, certos, margens = [], [], [], [], []
    for c in caso.campos:
        xs = posicoes(c.texto, c.x, caso.px, caso.mono)
        _, y0, _, y1 = f.getbbox(c.texto)
        X0, Y0 = int(xs[0] * s) - 2, int(c.y * s + y0) - 2
        X1, Y1 = int(xs[-1] * s + f.getlength(c.texto[-1])) + 3, int(c.y * s + y1) + 3
        L = lab[Y0:Y1, X0:X1, 0]
        Lf = lab_fundo[Y0:Y1, X0:X1, 0]
        if L.size == 0:
            continue
        g = tinta_gab[Y0:Y1, X0:X1]
        nucleo = g > 0.75 * g.max()
        # Contraste contra o fundo que SAIU, não contra o que devia sair.
        anel = g < 1
        # "Tinta" são os N pixels que mais se afastam do fundo, N = tamanho do
        # miolo do traço no gabarito. Não depende de alinhamento subpixel.
        Yc = lum[Y0:Y1, X0:X1]
        yb, n = np.median(Yc[anel]), max(1, int(nucleo.sum()))
        yt = np.median(Yc.ravel()[np.argsort(-np.abs(Yc.ravel() - yb))[:n]])
        contrastes.append((max(yt, yb) + 0.05) / (min(yt, yb) + 0.05))
        fundo_saida = np.median(L[anel])
        claro = Lf.mean() > 50
        passou = (L - fundo_saida) > 2.5 if claro else (fundo_saida - L) > 2.5
        if (yt < yb) == claro:  # texto branco em caixa colorida não tem "halo claro"
            halos.append(float((passou & (g < 4)).sum()) / max(1, int((g < 4).sum())))
        ink = np.abs(L - fundo_saida)
        topo = np.median(np.sort(ink.ravel())[-n:])
        if topo > 3:
            tracos.append(float((ink > topo / 2).sum()) / max(1, int((g > g.max() / 2).sum())))

        if not c.numerico:
            continue
        for i, ch in enumerate(c.texto):
            if ch not in DIGITOS:
                continue
            cx = xs[i] * s
            lw = int(f.getlength(ch)) + 1
            bx0, by0, _, by1 = f.getbbox("0")
            gy0, gh = int(c.y * s + by0), int(by1 - by0) + 1
            notas = {}
            for alvo in DIGITOS:
                t = Image.new("L", (lw, gh), 0)
                ImageDraw.Draw(t).text((cx - int(cx), c.y * s + 0 - gy0), alvo, font=f, fill=255)
                molde = np.array(t, np.float64)
                melhor = -1.0
                for dy in range(-2, 3):
                    for dx in range(-1, 3):
                        yy, xx = gy0 + dy, int(cx) + dx
                        jan = lab[yy:yy + gh, xx:xx + lw, 0]
                        if jan.shape == molde.shape:
                            v = np.abs(jan.astype(np.float64) - fundo_saida)
                            melhor = max(melhor, _ncc(v, molde))
                notas[alvo] = melhor
            certo = notas.pop(ch)
            certos.append(certo > max(notas.values()))
            margens.append(certo - max(notas.values()))

    def p95(mascara):
        return float(np.percentile(dE[mascara], 95)) if mascara.any() else 0.0

    return {
        "digitos": round(100 * float(np.mean(certos)), 1),
        "margem": round(float(np.percentile(margens, 10)), 3),
        "contraste": round(float(np.percentile(contrastes, 10)), 2),
        "fundo": round(p95(limpo & ~em_destaque), 2),
        "destaque": round(p95(limpo & em_destaque), 2),
        "halo": round(100 * float(np.mean(halos)) if halos else 0.0, 2),
        "traco": round(float(np.median(tracos)) if tracos else 0.0, 2),
    }


def rodar(pasta: str | None = None, so: str | None = None) -> dict:
    import main
    resultado = {}
    for caso in casos():
        if so and so not in caso.nome:
            continue
        entrada = caso.entrada()
        t = time.perf_counter()
        saida, cab = main.process_image(entrada, caso.modo, "auto", *entrada.shape[1::-1])
        ms = (time.perf_counter() - t) * 1000
        r = medir(caso, saida)
        r["ms"] = round(ms)
        r["modo"] = f'{cab["X-Image-Mode"]}/{cab["X-Image-Strength"]}'
        # Régua: a mesma imagem só ampliada, sem tratamento nenhum.
        h, w = saida.shape[:2]
        r["sem_tratar"] = medir(caso, cv2.resize(entrada, (w, h), interpolation=cv2.INTER_CUBIC))
        resultado[caso.nome] = r
        if pasta:
            os.makedirs(pasta, exist_ok=True)
            cv2.imwrite(os.path.join(pasta, f"{caso.nome}_antes.png"), entrada)
            cv2.imwrite(os.path.join(pasta, f"{caso.nome}_depois.png"), saida)
    return resultado


MEDIDAS = ["digitos", "margem", "contraste", "fundo", "destaque", "halo", "traco", "ms"]


def tabela(res: dict, base: dict | None = None) -> str:
    out = io.StringIO()
    print(f"{'caso':<15}{'modo':<15}" + "".join(f"{m:>16}" for m in MEDIDAS), file=out)
    for nome, r in res.items():
        linha = f"{nome:<15}{r['modo']:<15}"
        for m in MEDIDAS:
            ref = (base or {}).get(nome, {}).get(m) if base else r["sem_tratar"].get(m)
            linha += f"{r[m]!s:>8}" + (f"{'(' + str(ref) + ')':>8}" if ref is not None else " " * 8)
        print(linha, file=out)
    print("\nentre parênteses: " + ("a medição de base" if base else "só ampliada, sem tratar"),
          file=out)
    return out.getvalue()


def reprovas(res: dict) -> list[str]:
    """
    O piso, em números absolutos. Vale em qualquer máquina; a comparação com a
    base não, porque a fonte do sistema muda de uma para outra.
    """
    ruim = []
    for nome, r in res.items():
        cru = r["sem_tratar"]
        # Print de JPEG já chega com o fundo sujo: o piso é não sujar mais.
        teto_cor = {m: cru[m] + 1.0 if "jpeg" in nome else 0.5 for m in ("fundo", "destaque")}
        for ok, texto in [
            (r["digitos"] == 100.0, f"dígitos {r['digitos']}% (tem de ser 100)"),
            (r["margem"] >= 0.06, f"margem {r['margem']} (mínimo 0,06)"),
            (r["contraste"] >= 4.5, f"contraste {r['contraste']} (mínimo AA 4,5)"),
            (r["fundo"] <= teto_cor["fundo"], f"fundo mudou de cor, ΔE {r['fundo']}"),
            (r["destaque"] <= teto_cor["destaque"], f"destaque mudou de cor, ΔE {r['destaque']}"),
            (r["halo"] <= max(0.5, cru["halo"]), f"halo {r['halo']}%"),
        ]:
            if not ok:
                ruim.append(f"{nome}: {texto}")
    return ruim


if __name__ == "__main__":
    BASE = os.path.join(os.path.dirname(__file__), "base.json")
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="grava a medição")
    ap.add_argument("--contra", default=BASE, help="medição de base (padrão: bench/base.json)")
    ap.add_argument("--imagens", help="pasta para salvar antes/depois")
    ap.add_argument("--so", help="só os casos com este trecho no nome")
    ap.add_argument("--exigir", action="store_true", help="sai com erro abaixo do piso")
    a = ap.parse_args()
    r = rodar(a.imagens, a.so)
    base = json.load(open(a.contra, encoding="utf-8")) if os.path.exists(a.contra) else None
    sys.stdout.reconfigure(encoding="utf-8")
    print(tabela(r, base))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
    if a.exigir and (ruim := reprovas(r)):
        print("\n".join("reprovado: " + x for x in ruim))
        sys.exit(1)
