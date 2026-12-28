"""
Gemeinsame Teile der Seiten.

  * Kopf- und Fußzeile stehen einmal in design/teile/. In einer Seite genügt die Zeile
        <!-- KOPF:boden -->   bzw.   <!-- FUSS:boden -->
    boden, sand, floez und granit bestimmen Farbe und markierten Menüpunkt.
  * Die Karte der geologischen Führer auf der Startseite wird aus
    geotope/uebersicht/fuehrer.js gezeichnet, neue Gebiete erscheinen von selbst.

Wird von build.py und lunedi.py benutzt.
"""
import json
import math
import re
import shutil
from pathlib import Path


def kopf_und_fuss(site: Path, wurzel: str, aktiv: str) -> dict:
    """Kopf- und Fußzeile mit passenden Pfaden und markiertem Menüpunkt."""
    teile = {}
    for name in ("kopf", "fuss"):
        s = (site / "design" / "teile" / f"{name}.html").read_text(encoding="utf-8")
        teile[name] = s.replace("{{wurzel}}", wurzel).replace("{{schicht}}", aktiv)
    teile["kopf"] = teile["kopf"].replace(f'data-seite="{aktiv}"', 'aria-current="page"')
    teile["kopf"] = re.sub(r' data-seite="\w+"', "", teile["kopf"])
    teile["wurzel"] = wurzel
    return teile


def einsetzen(site: Path) -> None:
    """Ersetzt die Platzhalter in den Seiten im Hauptordner, in geotope/index.html und in den einzelnen Führern."""
    n = 0
    seiten = [(p, "./") for p in site.glob("*.html")] + [(site / "geotope" / "index.html", "../")]
    seiten += [(p, "../../") for p in site.glob("geotope/*/index.html")]
    for seite, wurzel in seiten:
        if not seite.exists():
            continue
        s = seite.read_text(encoding="utf-8")
        neu = re.sub(
            r"<!-- (KOPF|FUSS):(\w+) -->",
            lambda m: kopf_und_fuss(site, wurzel, m.group(2))[m.group(1).lower()].strip(), s,
        )
        if wurzel == "../../":                         # Führer: am Handy steht statt des Menüs der Weg zurück zur Übersicht
            neu = neu.replace("</header>", '  <a class="zurueck" href="../">← Alle Führer</a>\n</header>', 1)
        if neu != s:
            seite.write_text(neu, encoding="utf-8")
            n += 1
    shutil.rmtree(site / "design" / "teile")           # Bausteine selbst nicht veröffentlichen
    print(f"Kopf- und Fußzeile in {n} Seiten eingesetzt")


def icons(site: Path) -> None:
    """Setzt in jede Seite die Website-Icons (Tab-Leiste und Home-Bildschirm).

    Die Dateien favicon.svg, favicon-32.png, favicon.ico und apple-touch-icon.png
    liegen im Hauptordner. Seiten, die schon ein eigenes Icon haben, bleiben, wie sie sind.
    """
    n = 0
    for seite in site.rglob("*.html"):
        if "files" in seite.relative_to(site).parts:
            continue
        s = seite.read_text(encoding="utf-8")
        if 'rel="icon"' in s or "</head>" not in s:
            continue
        w = "../" * (len(seite.relative_to(site).parts) - 1) or "./"
        links = (f'<link rel="icon" href="{w}favicon.svg" type="image/svg+xml">\n'
                 f'<link rel="icon" href="{w}favicon-32.png" sizes="32x32" type="image/png">\n'
                 f'<link rel="apple-touch-icon" href="{w}apple-touch-icon.png">\n')
        seite.write_text(s.replace("</head>", links + "</head>", 1), encoding="utf-8")
        n += 1
    print(f"Icons in {n} Seiten eingesetzt")


# Ausschnitt der Karte auf der Startseite in Karteneinheiten: links, oben, Kantenlänge
AUSSCHNITT = (340, 45, 840)


def fuehrerkarte(site: Path) -> None:
    """Zeichnet die Gebiete der Führer in die Karte der Startseite (FUEHRER-Marken)."""
    daten, start = site / "geotope" / "uebersicht" / "fuehrer.js", site / "index.html"
    if not daten.exists():
        return
    d = json.loads(daten.read_text(encoding="utf-8").split("window.FUEHRER = ", 1)[1].rstrip().rstrip(";"))
    p = d["grundkarte"]["projektion"]
    # Lambert-Projektion, dieselbe wie in geotope/index.html
    rad, tan = math.radians, lambda b: math.tan(math.pi / 4 + math.radians(b) / 2)
    n = math.log(math.cos(rad(p["p1"])) / math.cos(rad(p["p2"]))) / math.log(tan(p["p2"]) / tan(p["p1"]))
    f = math.cos(rad(p["p1"])) * tan(p["p1"]) ** n / n
    r0, k = f / tan(p["lat0"]) ** n, 6371 / p["km_je_einheit"]

    def karte(lon, lat):
        rho, th = f / tan(lat) ** n, n * rad(lon - p["lon0"])
        return p["x0"] + k * rho * math.sin(th), p["y0"] - k * (r0 - rho * math.cos(th))

    x0, y0, kante = AUSSCHNITT
    pfade = []
    for g in d["karten"]:
        if g["zentrum"][1] < 0:                         # Südhalbkugel: nicht auf der Europakarte
            continue
        x, y = karte(*g["zentrum"])
        if not (x0 < x < x0 + kante and y0 < y < y0 + kante):
            continue
        ringe = ["L".join("%.0f %.0f" % karte(*c[:2]) for c in poly[0]) for poly in g["gebiet"]["coordinates"]]
        pfade.append('<path d="' + "".join(f"M{r}Z" for r in ringe) + '"/>')
    s = start.read_text(encoding="utf-8")
    neu, treffer = re.subn(
        r"(<!-- FUEHRER:ANFANG.*?-->).*?(<!-- FUEHRER:ENDE -->)",
        lambda m: f'{m.group(1)}\n<svg viewBox="{x0} {y0} {kante} {kante}" aria-hidden="true">\n' + "\n".join(pfade) + "\n</svg>\n" + m.group(2),
        s, flags=re.S,
    )
    if treffer:
        start.write_text(neu, encoding="utf-8")
        print(f"Startseite: {len(pfade)} Führergebiete auf der Karte")
