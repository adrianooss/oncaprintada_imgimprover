"""
Gancho do Claude Code: confere o arquivo que acabou de ser editado.

Barato de propósito (um arquivo, um ou dois segundos). Erro de sintaxe ou de
lint volta ao agente na hora, em vez de aparecer minutos depois na bateria.
Ligado em .claude/settings.json; para desligar, apague a entrada de lá.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def main() -> int:
    try:
        arq = Path(json.load(sys.stdin)["tool_input"]["file_path"]).resolve()
        rel = arq.relative_to(RAIZ).as_posix()
    except (KeyError, ValueError, TypeError):
        return 0  # sem arquivo, ou fora do projeto
    if not arq.exists():
        return 0

    if rel.endswith(".py"):
        try:
            compile(arq.read_text(encoding="utf-8"), rel, "exec")
        except SyntaxError as e:
            print(f"{rel}:{e.lineno}: {e.msg}", file=sys.stderr)
            return 2
    elif rel.startswith("frontend/src/") and rel.endswith((".js", ".jsx")):
        npx = shutil.which("npx")
        if npx and (RAIZ / "frontend/node_modules/eslint").exists():
            r = subprocess.run([npx, "eslint", str(arq)], cwd=RAIZ / "frontend",
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode:
                print((r.stdout + r.stderr)[-1500:], file=sys.stderr)
                return 2
    elif rel.startswith((".claude/skills/", ".claude/agents/")):
        subprocess.run([sys.executable, str(RAIZ / "scripts/harness.py")], capture_output=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
