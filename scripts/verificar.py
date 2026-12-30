"""
A porta de qualidade: um comando, tudo em paralelo, resposta curta.

    python scripts/verificar.py                 # tudo, menos Docker
    python scripts/verificar.py --so lint,api   # só algumas partes
    python scripts/verificar.py --docker        # confere a pilha que está de pé

Só imprime detalhe do que falhou; o log inteiro fica no caminho indicado.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BACK, FRONT = RAIZ / "backend", RAIZ / "frontend"
LOGS = Path(tempfile.gettempdir()) / "onca_verificar"
ENDERECO = "http://localhost:3000"


def python_do_backend() -> str:
    for p in (BACK / ".venv/Scripts/python.exe", BACK / ".venv/bin/python"):
        if p.exists():
            return str(p)
    return sys.executable


def partes() -> dict[str, tuple[Path, list[str]]]:
    py, npx = python_do_backend(), shutil.which("npx") or "npx"
    return {
        # A mais lenta primeiro: é ela que define o tempo total.
        "imagem": (BACK, [py, "-m", "pytest", "tests/test_imagem.py"]),
        "api": (BACK, [py, "-m", "pytest", "tests/test_api.py"]),
        "tela-1": (FRONT, [npx, "vitest", "run", "--shard=1/2"]),
        "tela-2": (FRONT, [npx, "vitest", "run", "--shard=2/2"]),
        "laboratorio": (BACK, [py, "-m", "bench.laboratorio", "--exigir"]),
        "build": (FRONT, [npx, "vite", "build"]),
        "lint": (FRONT, [npx, "eslint", "."]),
        "harness": (RAIZ, [sys.executable, "scripts/harness.py", "--conferir"]),
    }


def rodar(nome: str, pasta: Path, comando: list[str]) -> tuple[str, bool, str, float]:
    t = time.perf_counter()
    r = subprocess.run(comando, cwd=pasta, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", stdin=subprocess.DEVNULL,
                       env={**os.environ, "NO_COLOR": "1", "PYTHONUTF8": "1"})
    saida = r.stdout + r.stderr
    (LOGS / f"{nome}.log").write_text(saida, encoding="utf-8")
    return nome, r.returncode == 0, saida, time.perf_counter() - t


def resumo(saida: str) -> str:
    achados = re.findall(r"(\d+ (?:passed|failed|skipped))", saida)
    return ", ".join(dict.fromkeys(achados[-3:]))


def docker() -> list[tuple[str, bool, str]]:
    """O que só existe na imagem pronta: usuário, OCR, cabeçalhos, bundle, limite."""
    def pega(caminho):
        with urllib.request.urlopen(ENDERECO + caminho, timeout=10) as r:
            return r.read().decode("utf-8", "replace"), r.headers

    feitos = []
    quem = subprocess.run(["docker", "compose", "exec", "-T", "backend", "id"], cwd=RAIZ,
                          capture_output=True, text=True).stdout
    feitos.append(("R13 backend sem root", "uid=10001" in quem, quem.strip()))
    saude, _ = pega("/api/health")
    feitos.append(("OCR disponível", '"ocr":true' in saude.replace(" ", ""), saude))
    pagina, _ = pega("/")
    js = re.search(r"assets/index-[^\"]+\.js", pagina)
    corpo, cab = pega("/" + js.group(0)) if js else ("localhost:8000", {})
    feitos.append(("R12 bundle sem localhost", "localhost:8000" not in corpo, ""))
    feitos.append(("CSP e nosniff nos assets",
                   bool(cab.get("Content-Security-Policy") and cab.get("X-Content-Type-Options")), str(cab)))

    # Cicatriz: na VPS há outro proxy na frente, e todos os visitantes chegavam com o
    # IP dele. Um esgota o limite: o outro tem de passar, e inventar um endereço na
    # frente do seu não pode render limite novo.
    def pede(origem):
        r = urllib.request.Request(f"{ENDERECO}/api/enhance-cached?file_hash={'0' * 16}",
                                   data=b"", headers={"X-Forwarded-For": origem})
        try:
            return urllib.request.urlopen(r, timeout=10).status
        except urllib.error.HTTPError as e:
            return e.code
    with ThreadPoolExecutor(8) as fila:
        esgotou = 429 in fila.map(pede, ["198.51.100.1"] * 150)
    outro, forjado = pede("198.51.100.2"), pede("192.0.2.7, 198.51.100.1")
    feitos.append(("Limite de taxa por visitante", (esgotou, outro, forjado) == (True, 404, 429),
                   f"esgotou={esgotou} outro={outro} (404) forjado={forjado} (429)"))
    return feitos


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--so", help="partes separadas por vírgula: " + ", ".join(partes()))
    ap.add_argument("--docker", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if a.docker:
        ruim = False
        for nome, ok, detalhe in docker():
            ruim |= not ok
            print(f"{'ok    ' if ok else 'FALHOU'} {nome}" + ("" if ok else f"\n       {detalhe}"))
        return int(ruim)

    LOGS.mkdir(exist_ok=True)
    todas = partes()
    quais = [n.strip() for n in a.so.split(",")] if a.so else list(todas)
    if desconhecidas := [n for n in quais if n not in todas]:
        ap.error(f"não conheço: {', '.join(desconhecidas)}")

    t = time.perf_counter()
    # Quatro por vez: cada vitest ou OpenCV já usa vários núcleos e uns 500 MB.
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as fila:
        feitos = list(fila.map(lambda n: rodar(n, *todas[n]), quais))

    for nome, ok, saida, seg in feitos:
        print(f"{'ok    ' if ok else 'FALHOU'} {nome:<12}{seg:5.0f}s  {resumo(saida)}")
    for nome, ok, saida, _ in feitos:
        if ok:
            continue
        linhas = [l for l in saida.splitlines() if l.strip()]
        marcadas = [l for l in linhas if re.search(r"FAIL|^E  |Error|error|×|reprov", l)]
        print(f"\n--- {nome} ({LOGS / (nome + '.log')})")
        print("\n".join((marcadas or linhas)[-25:]))
    falhou = [n for n, ok, *_ in feitos if not ok]
    print(f"\n{'VERMELHO: ' + ', '.join(falhou) if falhou else 'VERDE'} em {time.perf_counter() - t:.0f}s")
    return int(bool(falhou))


if __name__ == "__main__":
    sys.exit(main())
