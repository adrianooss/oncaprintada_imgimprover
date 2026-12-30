"""
A mudança na imagem piorou a leitura? Tesseract julga o antes e o depois.

    python scripts/juiz.py                      # contra o último commit
    python scripts/juiz.py --contra outro.py    # contra outra versão do motor

Rode sempre que mexer em backend/imagem.py, mesmo com tudo verde: uma correção
já passou em todos os testes e no laboratório e fez o Tesseract errar 14 valores a
mais. Precisa do Docker e da imagem do backend (docker compose build backend).
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BACK = RAIZ / "backend"
IMAGEM_DOCKER = "onca_printada-backend"
# Abaixo disto a diferença é acaso (skill onca-laboratorio).
PERDA_EXATO, PERDA_ALGARISMO = 0.02, 0.01


def python_do_backend() -> str:
    for p in (BACK / ".venv/Scripts/python.exe", BACK / ".venv/bin/python"):
        if p.exists():
            return str(p)
    return sys.executable


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--contra", help="imagem.py de referência (padrão: o do último commit)")
    ap.add_argument("--motor", default=str(BACK / "imagem.py"), help="o motor julgado")
    a = ap.parse_args()

    if subprocess.run(["docker", "image", "inspect", IMAGEM_DOCKER], capture_output=True).returncode:
        print("Falta a imagem do backend. Ligue o Docker e rode: docker compose build backend")
        return 2

    with tempfile.TemporaryDirectory(prefix="onca_juiz_") as tmp:
        antes = Path(a.contra) if a.contra else Path(tmp) / "imagem_antes.py"
        if not a.contra:
            r = subprocess.run(["git", "show", "HEAD:backend/imagem.py"], cwd=RAIZ, capture_output=True)
            if r.returncode:
                print("O último commit não tem backend/imagem.py; use --contra.")
                return 2
            antes.write_bytes(r.stdout)

        pasta = Path(tmp) / "telas"

        def gerar(rotulo, motor):
            subprocess.run([python_do_backend(), "-m", "bench.juiz_ocr", "--gerar", str(pasta), "--so-motor",
                            "--rotulo", rotulo, "--pipeline", str(motor)], cwd=BACK, check=True,
                           stdout=subprocess.DEVNULL)

        with ThreadPoolExecutor(2) as fila:
            list(fila.map(gerar, ("antes", "depois"), (antes.resolve(), Path(a.motor).resolve())))
        r = subprocess.run(["docker", "run", "--rm", "--network", "none", "--tmpfs", "/tmp",
                            "-v", f"{pasta}:/x:ro", "-v", f"{BACK}:/b:ro", "-w", "/b", IMAGEM_DOCKER,
                            "python", "-m", "bench.juiz_ocr", "--ler", "/x"],
                           capture_output=True, text=True, encoding="utf-8", check=True)

    soma = {"antes": [0, 0, 0], "depois": [0, 0, 0]}
    for grupo, rotulo, exato, alg, n in re.findall(r"^(\S+)\s+(antes|depois)\s+(\d+)/\d+\s+(\d+)/(\d+)", r.stdout, re.M):
        for i, v in enumerate((exato, alg, n)):
            soma[rotulo][i] += int(v)
    print(r.stdout)
    (ea, aa, n), (ed, ad, _) = soma["antes"], soma["depois"]
    if not n:
        print("O juiz não leu nada.")
        return 2
    ruim = (ea - ed) / n > PERDA_EXATO or (aa - ad) / n > PERDA_ALGARISMO
    print(f"valor exato {ea} -> {ed}, algarismos {aa} -> {ad}, de {n}")
    print("PIOROU: ache a condição que separa os casos antes de aceitar." if ruim else "não piorou")
    return int(ruim)


if __name__ == "__main__":
    sys.exit(main())
