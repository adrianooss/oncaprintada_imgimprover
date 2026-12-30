"""
Segundo juiz: o Tesseract lendo os valores, um campo de cada vez.

O laboratório compara com o gabarito que ele mesmo desenhou; este aqui é de
fora, e já achou três defeitos que o outro não via. Os números oscilam: diferença
de meia dúzia em 500 campos é acaso, não melhoria.

No dia a dia use `python scripts/juiz.py`, que compara com o último commit. O
Tesseract só existe na imagem Docker e a fonte Arial só no Windows, por isso por
baixo são dois passos:

    python -m bench.juiz_ocr --gerar <pasta>
    docker run --rm --network none --tmpfs /tmp -v <pasta>:/x \\
        -v <raiz>/backend:/b:ro -w /b onca_printada-backend \\
        python -m bench.juiz_ocr --ler /x

Para comparar com outra versão do pipeline: --gerar com --rotulo e o imagem.py
dela em --pipeline; a mesma pasta aceita vários rótulos.
"""
from __future__ import annotations

import argparse
import glob
import importlib.util
import itertools
import json
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import cv2

from bench import laboratorio as lab

QUALIDADES = (50, 62, 78, 90)
TAMANHOS = (11.5, 12.5, 14)
TINTAS = ((160, 168, 176), (140, 140, 150), (95, 100, 90))


def telas():
    """Os casos do laboratório mais 36 telas que passaram por JPEG."""
    for c in lab.casos():
        yield c.nome, c, c.entrada()
    for q, px, tinta in itertools.product(QUALIDADES, TAMANHOS, TINTAS):
        c = lab.Caso("jpeg", px=px, passo=30 if px < 13 else 38, tinta=tinta).montar()
        jpg = cv2.imencode(".jpg", c.entrada(), [cv2.IMWRITE_JPEG_QUALITY, q])[1]
        yield f"jpeg q{q} {px} {tinta[0]}", c, cv2.imdecode(jpg, cv2.IMREAD_COLOR)


def gerar(pasta: str, rotulo: str, pipeline: str | None, so_motor: bool = False) -> None:
    caminho = pipeline or os.path.join(os.path.dirname(os.path.dirname(__file__)), "imagem.py")
    spec = importlib.util.spec_from_file_location("pipeline_julgado", caminho)
    motor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(motor)
    os.makedirs(pasta, exist_ok=True)
    fichas = {}

    def uma(t):
        nome, c, entrada = t
        modo = c.modo if c.modo != "auto" else motor.detect_mode(entrada)[0]
        saida = motor.processar(entrada, modo, "medium")[0]
        h, w = saida.shape[:2]
        cv2.imwrite(f"{pasta}/{nome}__{rotulo}.png", saida)
        if not so_motor:
            cv2.imwrite(f"{pasta}/{nome}__so ampliada.png",
                        cv2.resize(entrada, (w, h), interpolation=cv2.INTER_CUBIC))
        fichas[nome] = {"largura": c.largura, "px": c.px,
                        "campos": [(f.texto, f.x, f.y) for f in c.campos if f.numerico]}

    with ThreadPoolExecutor(4) as fila:
        list(fila.map(uma, telas()))
    with open(f"{pasta}/fichas.json", "w", encoding="utf-8") as f:
        json.dump(fichas, f)
    print(f"{len(fichas)} telas em {pasta}")


def ler(pasta: str) -> None:
    os.environ["OMP_THREAD_LIMIT"] = "1"  # o paralelismo é nosso, não dele
    import pytesseract

    with open(f"{pasta}/fichas.json", encoding="utf-8") as f:
        fichas = json.load(f)

    def algarismos(t):
        return "".join(c for c in t if c.isdigit())

    def uma(caminho):
        nome, rotulo = os.path.basename(caminho)[:-4].split("__")
        img, ficha = cv2.imread(caminho), fichas[nome]
        s, px, lidos = img.shape[1] / ficha["largura"], ficha["px"], []
        for texto, x, y in ficha["campos"]:
            rec = img[max(0, int((y - 3) * s)):int((y + px * 1.35 + 2) * s),
                      max(0, int((x - 6) * s)):int((x + len(texto) * px * 0.62 + 8) * s)]
            rec = cv2.copyMakeBorder(rec, 12, 12, 12, 12, cv2.BORDER_REPLICATE)
            lido = pytesseract.image_to_string(
                rec, lang="por", config="--psm 7 -c tessedit_char_whitelist=0123456789.,-").strip()
            lidos.append((lido == texto, algarismos(lido) == algarismos(texto)))
        return nome.split(" ")[0], rotulo, lidos

    soma = defaultdict(lambda: [0, 0, 0])
    with ThreadPoolExecutor(os.cpu_count() or 4) as fila:
        for grupo, rotulo, lidos in fila.map(uma, sorted(glob.glob(f"{pasta}/*.png"))):
            t = soma[grupo, rotulo]
            t[0] += sum(a for a, _ in lidos)
            t[1] += sum(b for _, b in lidos)
            t[2] += len(lidos)
    print(f"{'tela':<16}{'versão':<16}{'valor exato':>14}{'algarismos':>14}")
    for (grupo, rotulo), (exato, so_num, n) in sorted(soma.items()):
        print(f"{grupo:<16}{rotulo:<16}{f'{exato}/{n}':>14}{f'{so_num}/{n}':>14}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gerar", metavar="PASTA")
    ap.add_argument("--ler", metavar="PASTA")
    ap.add_argument("--rotulo", default="atual")
    ap.add_argument("--pipeline", help="caminho de outro imagem.py")
    ap.add_argument("--so-motor", action="store_true", help="sem a referência só ampliada")
    a = ap.parse_args()
    if a.gerar:
        gerar(a.gerar, a.rotulo, a.pipeline, a.so_motor)
    elif a.ler:
        ler(a.ler)
    else:
        ap.print_help()
