#!/usr/bin/env python3
"""Homelab: verificador determinista (sin IA) de la documentación y stacks.

Comprueba en milisegundos y con 0 tokens:
1. Enlaces Markdown locales rotos en AGENTS.md, README.md, docs/ y stacks/.
2. ADRs en docs/decisiones/: numeración sin duplicados, todos indexados en
   docs/decisiones/README.md y con línea de Estado.
3. Ausencia de emojis prohibidos en el repositorio.
4. Ausencia de imágenes Docker con etiqueta :latest en stacks/*/compose.yaml.
5. Longitud controlada de docs/HOT.md (caché rápida <= 60 líneas).

Uso: python3 scripts/verificar-docs.py
Salida: 0 si todo está bien, 2 si hay errores.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MD_LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0000FE0F]")
CODE_FENCE = re.compile(r"```.*?```", re.S)
ADR_FILE = re.compile(r"^(\d{4})-[a-z0-9-]+\.md$")
ADR_INDEX_LINK = re.compile(r"\((\d{4}-[a-z0-9-]+\.md)\)")


def rel(p):
    return str(p.relative_to(ROOT))


def archivos_md():
    lista = []
    for fijo in ("AGENTS.md", "README.md"):
        p = ROOT / fijo
        if p.exists():
            lista.append(p)
    for carpeta in ("docs", "stacks"):
        d = ROOT / carpeta
        if d.exists():
            lista.extend(sorted(d.rglob("*.md")))
    return lista


def comprobar_enlaces_y_emojis(md_files):
    errs = []
    for p in md_files:
        texto = p.read_text(encoding="utf-8")
        sin_bloques = CODE_FENCE.sub("", texto)
        # Emojis en todo el archivo
        if EMOJI.search(texto):
            errs.append(f"{rel(p)}: contiene emoji (prohibido por AGENTS.md)")
        # Enlaces locales (ignora http/https/mailto/smb/anclas puras)
        for destino in MD_LINK.findall(sin_bloques):
            destino = destino.strip().split()[0]
            if not destino or destino.startswith(("#", "http://", "https://", "mailto:", "smb://")):
                continue
            ruta_rel = destino.split("#", 1)[0]
            if not ruta_rel:
                continue
            objetivo = (p.parent / ruta_rel).resolve()
            if not objetivo.exists():
                errs.append(f"{rel(p)}: enlace roto -> {destino}")
    return errs


def comprobar_adrs():
    errs = []
    dir_adr = ROOT / "docs" / "decisiones"
    readme = dir_adr / "README.md"
    if not readme.exists():
        return ["docs/decisiones/README.md: no existe"]
    indexados = set(ADR_INDEX_LINK.findall(readme.read_text(encoding="utf-8")))
    numeros = {}
    reales = set()
    for p in sorted(dir_adr.glob("*.md")):
        if p.name == "README.md":
            continue
        m = ADR_FILE.match(p.name)
        if not m:
            errs.append(f"{rel(p)}: nombre de ADR fuera de formato NNNN-slug.md")
            continue
        num = m.group(1)
        if num in numeros:
            errs.append(f"{rel(p)}: número de ADR duplicado ({num}, ya usado en {numeros[num]})")
        numeros[num] = p.name
        reales.add(p.name)
        texto = p.read_text(encoding="utf-8")
        if "**Estado:**" not in texto:
            errs.append(f"{rel(p)}: falta línea '**Estado:**'")
    for falta in sorted(reales - indexados):
        errs.append(f"docs/decisiones/README.md: falta indexar {falta}")
    for sobra in sorted(indexados - reales):
        errs.append(f"docs/decisiones/README.md: enlaza a ADR inexistente {sobra}")
    return errs


def comprobar_compose():
    errs = []
    for p in sorted((ROOT / "stacks").rglob("compose.yaml")):
        for i, linea in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            s = linea.strip()
            if s.startswith("image:") and ":latest" in s:
                errs.append(f"{rel(p)}:{i}: imagen con :latest (fijar versión/digest)")
    return errs


def comprobar_hot():
    hot = ROOT / "docs" / "HOT.md"
    if not hot.exists():
        return ["docs/HOT.md: no existe"]
    n = len(hot.read_text(encoding="utf-8").splitlines())
    if n > 60:
        return [f"docs/HOT.md: demasiado largo ({n} líneas, máximo 60 para caché rápida)"]
    return []


def main():
    md_files = archivos_md()
    errs = []
    errs.extend(comprobar_enlaces_y_emojis(md_files))
    errs.extend(comprobar_adrs())
    errs.extend(comprobar_compose())
    errs.extend(comprobar_hot())
    for e in errs:
        print(f"ERROR: {e}", file=sys.stderr)
    print(f"verificar-docs: {len(errs)} problema(s) en {len(md_files)} archivos Markdown")
    return 2 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
