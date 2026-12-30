"""
Mantém o harness dos agentes inteiro e igual para o Claude Code e para o Codex.

    python scripts/harness.py             # gera os espelhos
    python scripts/harness.py --conferir  # só confere (CI e scripts/verificar.py)

Fonte única: .claude/skills e .claude/agents. Os espelhos são gerados:
    .agents/skills/        cópia das skills (é onde o Codex procura)
    .codex/agents/*.toml   os subagentes no formato do Codex

Edite sempre em .claude/; o que for escrito no espelho é sobrescrito.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SKILLS, AGENTES = RAIZ / ".claude/skills", RAIZ / ".claude/agents"
ESPELHO_SKILLS, ESPELHO_AGENTES = RAIZ / ".agents/skills", RAIZ / ".codex/agents"

DESCRICAO_MAX = 1536   # o Claude Code corta a descrição da skill aqui
SKILL_MAX_LINHAS = 200  # o SKILL.md inteiro entra no contexto a cada uso


def ler(p: Path) -> str:
    return p.read_text(encoding="utf-8").replace("\r\n", "\n")


def separar(texto: str) -> tuple[dict[str, str], str]:
    m = re.match(r"---\n(.*?)\n---\n(.*)", texto, re.S)
    if not m:
        return {}, texto
    return dict(re.findall(r"^([\w-]+):[ ]*(.*)$", m.group(1), re.M)), m.group(2)


def para_codex(md: str) -> str:
    cab, corpo = separar(md)
    corpo = corpo.strip().replace(".claude/skills/", ".agents/skills/")
    if "'''" in corpo or '"' in cab["description"]:
        raise ValueError(f"{cab['name']}: aspas que o TOML não aceita")
    return (f'name = "{cab["name"]}"\ndescription = "{cab["description"]}"\n'
            f"developer_instructions = '''\n{corpo}\n'''\n")


def espelhos() -> dict[Path, str]:
    feito = {ESPELHO_SKILLS / p.relative_to(SKILLS): ler(p)
             for p in sorted(SKILLS.rglob("*")) if p.is_file()}
    feito |= {ESPELHO_AGENTES / f"{p.stem}.toml": para_codex(ler(p)) for p in sorted(AGENTES.glob("*.md"))}
    return feito


def problemas() -> list[str]:
    ruim = []
    for p in sorted(SKILLS.glob("*/SKILL.md")):
        cab, corpo = separar(ler(p))
        nome = p.parent.name
        if cab.get("name") != nome:
            ruim.append(f"{nome}: `name` diferente da pasta")
        if not cab.get("description") or len(cab["description"]) > DESCRICAO_MAX:
            ruim.append(f"{nome}: descrição vazia ou acima de {DESCRICAO_MAX} caracteres")
        if (n := corpo.count("\n")) > SKILL_MAX_LINHAS:
            ruim.append(f"{nome}: {n} linhas; o que é consulta vai para references/")

    textos = [*SKILLS.rglob("*.md"), *AGENTES.glob("*.md"), RAIZ / "AGENTS.md", RAIZ / "CLAUDE.md"]
    regras = ler(SKILLS / "onca-printada/SKILL.md")
    definidas = set(re.findall(r"\*\*(R\d+[a-z]?) ", regras))
    for p in textos:
        t, onde = ler(p), p.relative_to(RAIZ).as_posix()
        for alvo in re.findall(r"`((?:backend|frontend|scripts|docs|references|\.claude|\.github)/[\w./-]+)`", t):
            base = RAIZ
            if alvo.startswith("references/"):
                base = p.parent.parent if p.parent.name == "references" else p.parent
            if not (base / alvo).exists():
                ruim.append(f"{onde}: cita `{alvo}`, que não existe")
        for r in sorted(set(re.findall(r"\bR\d{1,2}[a-z]?\b", t)) - definidas):
            ruim.append(f"{onde}: cita {r}, que não está definida no SKILL.md")
        # Contagem escrita à mão envelhece: já houve arquivo dizendo 28, 31, 59 e 82.
        for n in re.findall(r"\b\d{2,} testes\b", t):
            ruim.append(f"{onde}: contagem fixa ({n}); quem conta é scripts/verificar.py")
    return ruim


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--conferir", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    certos, ruim = espelhos(), problemas()
    existentes = {p for d in (ESPELHO_SKILLS, ESPELHO_AGENTES) if d.exists()
                  for p in d.rglob("*") if p.is_file()}
    velhos = [p for p, t in certos.items() if not p.exists() or ler(p) != t]
    sobras = sorted(existentes - certos.keys())

    if a.conferir:
        ruim += [f"{p.relative_to(RAIZ).as_posix()}: desatualizado; rode python scripts/harness.py" for p in velhos]
    else:
        for p in velhos:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(certos[p], encoding="utf-8", newline="\n")
        print(f"{len(velhos)} espelho(s) atualizado(s), {len(certos)} no total")
    # Sobra pode ser coisa sua: avisa, não apaga.
    ruim += [f"{p.relative_to(RAIZ).as_posix()}: sem fonte em .claude/; apague ou traga para lá" for p in sobras]

    for r in ruim:
        print("reprovado:", r)
    if not ruim:
        print("harness em dia")
    return int(bool(ruim))


if __name__ == "__main__":
    sys.exit(main())
