#!/usr/bin/env python3
"""
Baut die Website für GitHub Pages.

Aufruf:  python3 build.py <quellordner> <zielordner>

Schritte:
  1. Kopiert die Website (ohne .git, .github, .DS_Store, Build-Ordner),
     erzeugt die Seiten der Reihe Lignite-Lunedi aus lunedi/ (siehe lunedi.py)
     und setzt Kopf- und Fußzeile in die Seiten ein (siehe teile.py)
  2. Bilder: verkleinert (max. 1920 px) und in WebP umgewandelt, Verweise angepasst
  3. Alle CSS-Dateien werden minifiziert
  4. HTML: Lazy Loading für Bilder

Benötigt nur Python 3 und Pillow (pip install pillow).
"""
import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageOps

sys.dont_write_bytecode = True      # keinen Ordner __pycache__ im Repo anlegen
import lunedi  # noqa: E402
import teile  # noqa: E402

MAX_SIDE = 1920          # längste Bildkante in Pixel
WEBP_QUALITY = 80
RASTER_EXT = {".png", ".jpg", ".jpeg", ".gif"}
SKIP_NAMES = {".git", ".github", ".DS_Store", "_site", "optimize", "node_modules"}
ICON_PREFIXES = ("favicon", "apple-touch-icon")   # Icons im Hauptordner nicht umwandeln
DOWNLOAD_DIR = "files"   # Ordner mit Downloads: Inhalte bleiben unangetastet


# --------------------------------------------------------------------------- #
# Hilfsfunktionen
# --------------------------------------------------------------------------- #
def copy_site(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)

    def ignore(_dir, names):
        return [n for n in names if n in SKIP_NAMES]

    shutil.copytree(src, dst, ignore=ignore)


def text_files(root: Path, *exts):
    for p in root.rglob("*"):
        if p.is_file() and p.suffix.lower() in exts:
            yield p


def in_downloads(site: Path, p: Path) -> bool:
    """True, wenn die Datei im Download-Ordner liegt."""
    return DOWNLOAD_DIR in p.relative_to(site).parts


def site_json_files(site: Path):
    """JSON-Dateien der Website (z. B. blog/blog.json), ohne Downloads."""
    for p in text_files(site, ".json"):
        if not in_downloads(site, p):
            yield p


def fmt(n: int) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{n / 1e3:.0f} KB"


# --------------------------------------------------------------------------- #
# 1. Bilder
# --------------------------------------------------------------------------- #
def is_animated(im: Image.Image) -> bool:
    return getattr(im, "is_animated", False) and getattr(im, "n_frames", 1) > 1


def optimize_images(site: Path) -> dict:
    """Wandelt Rasterbilder in WebP um. Gibt {alter_name: neuer_name} zurück.

    Die Verweise werden später nur über den Dateinamen umgeschrieben. Deshalb
    läuft die Umwandlung in zwei Phasen: erst alle Bilder umwandeln, dann pro
    Dateiname prüfen, ob das Ergebnis in allen Ordnern gleich ist. Nur dann
    werden die Originale gelöscht. Bei abweichenden Ergebnissen (gleicher Name
    in mehreren Ordnern, aber nicht überall umgewandelt) bleiben alle Originale
    dieses Namens erhalten, damit kein Verweis ins Leere zeigt.
    """
    # Phase 1: umwandeln, Originale noch nicht löschen
    results = []                                  # (original, webp | None, alt, neu)
    for p in list(site.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in RASTER_EXT:
            continue
        if in_downloads(site, p):                 # Downloads unangetastet lassen
            continue
        if p.parent == site and p.name.startswith(ICON_PREFIXES):   # Website-Icons bleiben PNG (iOS braucht PNG)
            continue
        size_in = p.stat().st_size
        out = None
        try:
            im = Image.open(p)
            if is_animated(im):
                results.append((p, None, size_in, 0))
                continue
            im = ImageOps.exif_transpose(im)
            im.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
            has_alpha = im.mode in ("RGBA", "LA", "P") and (
                im.mode != "P" or "transparency" in im.info
            )
            im = im.convert("RGBA" if has_alpha else "RGB")
            out = p.with_suffix(".webp")
            if out.exists() and out != p:
                out = p.with_name(p.stem + "-" + p.suffix.lower().lstrip(".") + ".webp")
            im.save(out, "WEBP", quality=WEBP_QUALITY, method=6)
        except Exception as e:  # defekte Datei o. ä.: Original behalten
            print(f"  ! {p.name}: {e}")
            results.append((p, None, size_in, 0))
            continue
        size_out = out.stat().st_size
        if size_out >= size_in:          # WebP bringt nichts -> Original behalten
            out.unlink()
            results.append((p, None, size_in, 0))
            continue
        results.append((p, out, size_in, size_out))

    # Phase 2: pro Dateiname prüfen, ob das Ergebnis überall gleich ist
    outcomes = {}
    for p, out, _, _ in results:
        outcomes.setdefault(p.name, set()).add(out.name if out else None)
    conflicts = {name for name, outs in outcomes.items() if len(outs) > 1}

    renames, before, after = {}, 0, 0
    for p, out, size_in, size_out in results:
        if out is None:
            continue
        if p.name in conflicts:          # Original behalten, WebP verwerfen
            out.unlink()
            continue
        p.unlink()
        renames[p.name] = out.name
        before += size_in
        after += size_out

    print(f"Bilder: {len(renames)} Dateinamen umgewandelt, {fmt(before)} -> {fmt(after)}")
    if conflicts:
        print("  Nicht umgewandelt (gleicher Dateiname in mehreren Ordnern mit "
              "unterschiedlichem Ergebnis): " + ", ".join(sorted(conflicts)))
    return renames


def rewrite_image_refs(site: Path, renames: dict) -> None:
    if not renames:
        return
    names = sorted(renames, key=len, reverse=True)
    pattern = re.compile(r"(?<![\w.-])(" + "|".join(re.escape(n) for n in names) + r")(?![\w.-])")
    # HTML und CSS überall, JSON nur außerhalb des Download-Ordners
    targets = list(text_files(site, ".html", ".css")) + list(site_json_files(site))
    for f in targets:
        s = f.read_text(encoding="utf-8")
        new = pattern.sub(lambda m: renames[m.group(1)], s)
        if new != s:
            f.write_text(new, encoding="utf-8")


# --------------------------------------------------------------------------- #
# 2. CSS: kleiner Parser, Entfernen ungenutzter Regeln, Minifizieren
# --------------------------------------------------------------------------- #
def strip_comments(css: str) -> str:
    out, i, n = [], 0, len(css)
    while i < n:
        c = css[i]
        if c in "\"'":
            j = i + 1
            while j < n and css[j] != c:
                j += 2 if css[j] == "\\" else 1
            out.append(css[i : j + 1])
            i = j + 1
        elif css.startswith("/*", i):
            j = css.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def parse_blocks(css: str):
    """Zerlegt CSS in eine Liste aus (prelude, body) bzw. ('@stmt', text).
    body ist bei verschachtelten At-Regeln wieder eine Liste."""
    items, i, n = [], 0, len(css)
    while i < n:
        # Prelude bis '{' oder ';' lesen (Strings/Klammern beachten)
        j, depth = i, 0
        while j < n:
            c = css[j]
            if c in "\"'":
                k = j + 1
                while k < n and css[k] != c:
                    k += 2 if css[k] == "\\" else 1
                j = k + 1
                continue
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            elif depth == 0 and c in "{;}":
                break
            j += 1
        prelude = css[i:j].strip()
        if j >= n:
            if prelude:
                items.append(("@stmt", prelude))
            break
        if css[j] in ";}":
            if prelude:
                items.append(("@stmt", prelude + ";"))
            i = j + 1
            continue
        # Passende schließende Klammer suchen
        k, depth = j + 1, 1
        while k < n and depth:
            c = css[k]
            if c in "\"'":
                m = k + 1
                while m < n and css[m] != c:
                    m += 2 if css[m] == "\\" else 1
                k = m + 1
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            k += 1
        body = css[j + 1 : k - 1]
        low = prelude.lower()
        if low.startswith(("@media", "@supports", "@layer", "@container", "@document")):
            items.append((prelude, parse_blocks(body)))
        else:
            items.append((prelude, body))
        i = k
    return items


def minify_decls(body: str) -> str:
    body = re.sub(r"\s+", " ", body).strip()
    body = re.sub(r"\s*([:;,{}>])\s*", r"\1", body)
    # Leerzeichen in calc() wiederherstellen ist nicht nötig: +/- bleiben erhalten
    return body.rstrip(";")


def minify_prelude(p: str) -> str:
    p = re.sub(r"\s+", " ", p).strip()
    p = re.sub(r"\s*([,>~+])\s*(?![^(]*\))", r"\1", p)
    p = re.sub(r"\s*,\s*", ",", p)
    return p


def serialize(items) -> str:
    out = []
    for prelude, body in items:
        if prelude == "@stmt":
            out.append(re.sub(r"\s+", " ", body).strip())
        elif isinstance(body, list):
            out.append(re.sub(r"\s+", " ", prelude).strip() + "{" + serialize(body) + "}")
        elif prelude.lower().startswith("@keyframes") or prelude.lower().startswith("@-webkit-keyframes"):
            inner = parse_blocks(body)
            out.append(re.sub(r"\s+", " ", prelude).strip() + "{" + serialize(inner) + "}")
        else:
            decls = minify_decls(body)
            if decls:
                out.append(minify_prelude(prelude) + "{" + decls + "}")
    return "".join(out)


def optimize_css(site: Path) -> None:
    before = after = 0
    for f in text_files(site, ".css"):
        raw = f.read_text(encoding="utf-8")
        before += len(raw.encode())
        items = parse_blocks(strip_comments(raw))
        new = serialize(items)
        f.write_text(new, encoding="utf-8")
        after += len(new.encode())
    print(f"CSS: {fmt(before)} -> {fmt(after)}")


# --------------------------------------------------------------------------- #
# 3. HTML
# --------------------------------------------------------------------------- #
IMG_RE = re.compile(r"<img\b([^>]*)>", re.I)


def optimize_html(site: Path) -> None:
    for f in text_files(site, ".html"):
        s = f.read_text(encoding="utf-8")

        # Bilder: die ersten zwei (Logo/Kopfbereich) sofort, alle weiteren "lazy"
        count = [0]

        def lazy(m):
            attrs = m.group(1)
            count[0] += 1
            if count[0] <= 2 or "loading=" in attrs:
                return m.group(0)
            return f'<img loading="lazy" decoding="async"{attrs}>'

        s = IMG_RE.sub(lazy, s)
        f.write_text(s, encoding="utf-8")
    print("HTML: Lazy Loading eingesetzt")


def dir_size(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, dst = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    copy_site(src, dst)
    start = dir_size(dst)
    lunedi.bauen(dst)
    teile.fuehrerkarte(dst)
    teile.einsetzen(dst)
    rewrite_image_refs(dst, optimize_images(dst))
    teile.icons(dst)
    optimize_css(dst)
    optimize_html(dst)
    (dst / ".nojekyll").touch()
    print(f"Gesamt: {fmt(start)} -> {fmt(dir_size(dst))}")


if __name__ == "__main__":
    main()
