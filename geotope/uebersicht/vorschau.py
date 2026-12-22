# -*- coding: utf-8 -*-
"""
Vorschaubilder der Führerkarte für die Seite „Unterwegs“
========================================================

Was das Skript macht
--------------------
Es zeichnet zwei Bilder: vorschau.svg (Querformat) und vorschau-schmal.svg
(Hochformat fürs Handy). Zu sehen sind die Reliefkarte, die Gebiete der
Führer in Wegrot, die gezeichneten Wahrzeichen und der Ammonit aus Gürichs
Riesengebirgsführer von 1900.

gebiete.py ruft dieses Skript am Ende auf, und der GitHub-Workflow führt
gebiete.py bei jedem Push aus. Neue Führer erscheinen also von selbst:
  * Der Kartenausschnitt wird so gewählt, dass alle Gebiete hineinpassen.
  * Jedes Wahrzeichen bekommt einen freien Platz neben seinem Gebiet. Ist
    keiner mehr frei, fällt das Wahrzeichen weg und nur das rote Gebiet
    bleibt – so wird die Karte auch mit vielen Führern nicht überladen.
  * "wahrzeichen": false unter "ansicht" in fuehrer.json schaltet alle ab.

Ein Bild in einem <img> darf keine anderen Dateien nachladen. Deshalb werden
Relief, Ammonit und Zeichnungen direkt in die SVG-Datei hineingeschrieben.

Aufruf von Hand (normalerweise nicht nötig):
    python geotope/uebersicht/vorschau.py

Benötigt: Python 3.9+ und Pillow.
"""

import base64
import io
import json
import math
import re
from pathlib import Path

from PIL import Image

ORDNER = Path(__file__).resolve().parent
DATEN = ORDNER / "fuehrer.js"                       # von gebiete.py erzeugt
AMMONIT = ORDNER / "bilder" / "riesengebirge.webp"

ROT, ROT_RAND, HELL, MEER = "#e2675b", "#f0897e", "#ecebe5", "#22384c"

# Die zwei Fassungen. "frei" ist die Fläche (links, oben, rechts, unten), in der
# die Gebiete liegen sollen; daneben bleibt Platz für Ammonit und Schild.
FASSUNGEN = [
    {"datei": "vorschau.svg", "b": 1080, "h": 675, "frei": (350, 70, 985, 600), "icon": 104,
     "ammonit": (-56, 150, 330), "neben": (842, 512, 220), "schild": (20, 575, 240, 100)},
    {"datei": "vorschau-schmal.svg", "b": 600, "h": 720, "frei": (120, 70, 500, 560), "icon": 92,
     "ammonit": (-78, 372, 230), "neben": (412, 576, 170), "schild": (10, 630, 240, 90)},
]


# --------------------------------------------------------------------------- #
# Kartenprojektion (Lambert, dieselbe wie in werkstatt/grundkarte.py und index.html)
# --------------------------------------------------------------------------- #
def lambert(p):
    """Liefert eine Funktion, die Länge/Breite in Karteneinheiten umrechnet."""
    r = math.radians
    n = math.log(math.cos(r(p["p1"])) / math.cos(r(p["p2"]))) / math.log(
        math.tan(math.pi / 4 + r(p["p2"]) / 2) / math.tan(math.pi / 4 + r(p["p1"]) / 2))
    f = math.cos(r(p["p1"])) * math.tan(math.pi / 4 + r(p["p1"]) / 2) ** n / n
    rho0 = f / math.tan(math.pi / 4 + r(p["lat0"]) / 2) ** n
    k = 6371 / p["km_je_einheit"]

    def hin(lon, lat):
        rho = f / math.tan(math.pi / 4 + r(lat) / 2) ** n
        th = n * r(lon - p["lon0"])
        return p["x0"] + k * rho * math.sin(th), p["y0"] - k * (rho0 - rho * math.cos(th))
    return hin


def plattkarte(nk):
    """Einfache Projektion für eine Nebenkarte; die Mitte liegt in der Bildmitte."""
    k = 111.2 / nk["km_je_einheit"]
    c = math.cos(math.radians(nk["lat0"]))
    return lambda lon, lat: (nk["b"] / 2 + (lon - nk["lon0"]) * k * c, nk["h"] / 2 - (lat - nk["lat0"]) * k)


def ringe(karte, proj):
    """Außenringe aller Teilflächen einer Karte in Bildkoordinaten."""
    return [[proj(*pt) for pt in poly[0]] for poly in karte["gebiet"]["coordinates"]]


def pfad(rs):
    return "".join("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in r) + "Z" for r in rs)


def verteilen(karten, g):
    """Teilt die Karten auf: Hauptkarte Europa, Nebenkarten, außerhalb von beidem."""
    hin = lambert(g["projektion"])
    b0 = g["bilder"][0]
    haupt, neben, aussen = [], {}, []
    for k in karten:
        nk = next((n for n in g["nebenkarten"]
                   if 0 <= plattkarte(n)(*k["zentrum"])[0] <= n["b"] and 0 <= plattkarte(n)(*k["zentrum"])[1] <= n["h"]
                   and abs(k["zentrum"][0] - n["lon0"]) < 60), None)
        x, y = hin(*k["zentrum"]) if k["zentrum"][1] > -20 else (1e9, 1e9)
        if nk:
            neben.setdefault(nk["id"], []).append(k)
        elif b0["x"] < x < b0["x"] + b0["b"] and b0["y"] < y < b0["y"] + b0["h"]:
            haupt.append(k)
        else:
            aussen.append(k)
    return haupt, neben, aussen


# --------------------------------------------------------------------------- #
# Platz für die Wahrzeichen suchen (gleiches Verfahren wie in index.html)
# --------------------------------------------------------------------------- #
def platzieren(gebiete, iw, ih, bild, gesperrt):
    """
    gebiete: Liste mit id, c (Mitte), pts (Randpunkte), hint (Wunschabstand oder None)
    Ergebnis: {id: (x, y)} – Mitte des Wahrzeichens; ohne freien Platz fehlt der Eintrag.
    """
    belegt, ergebnis = list(gesperrt), {}
    for g in sorted(gebiete, key=lambda g: g["hint"] is None):
        cx, cy = g["c"]
        kandidaten = [(h[0], h[1], -1.0) for h in (g["hint"] or [])]
        for d in (0.7, 0.95, 1.25, 1.6):                     # erst nah, dann weiter weg
            for i in range(16):
                w = math.pi / 8 * i
                kandidaten.append((d * iw * math.cos(w), d * iw * 0.8 * math.sin(w), 0.0))
        best = None
        for dx, dy, bonus in kandidaten:
            x0, y0 = cx + dx - iw / 2, cy + dy - ih / 2
            x1, y1 = x0 + iw, y0 + ih
            if x0 < 4 or y0 < 4 or x1 > bild[0] - 4 or y1 > bild[1] - 4:
                continue                                     # ragt aus dem Bild
            if any(x0 < b[2] and x1 > b[0] and y0 < b[3] and y1 > b[1] for b in belegt):
                continue                                     # überdeckt anderes
            kosten = math.hypot(dx, dy) / iw + bonus
            for o in gebiete:                                # Gebiete möglichst frei lassen
                t = sum(x0 < px < x1 and y0 < py < y1 for px, py in o["pts"]) / len(o["pts"])
                kosten += t * (1.2 if o is g else 2.0)
            if best is None or kosten < best[0]:
                best = (kosten, cx + dx, cy + dy)
        if best and best[0] < 2.4:
            ergebnis[g["id"]] = best[1:]
            belegt.append((best[1] - iw / 2, best[2] - ih / 2, best[1] + iw / 2, best[2] + ih / 2))
    return ergebnis


# --------------------------------------------------------------------------- #
# Bildteile
# --------------------------------------------------------------------------- #
def als_daten(bild, qualitaet=78):
    """Bild als WebP-Text, der direkt in der SVG-Datei stehen kann."""
    puffer = io.BytesIO()
    bild.save(puffer, "WEBP", quality=qualitaet, method=6)
    return "data:image/webp;base64," + base64.b64encode(puffer.getvalue()).decode()


def relief(g, x0, y0, b, h, px):
    """Schneidet den Ausschnitt (in Karteneinheiten) aus den Reliefbildern, px Pixel breit."""
    f = px / b
    aus = Image.new("RGB", (px, round(h * f)), MEER)
    for t in g["bilder"]:                                    # erst grob, dann das feine Bild darüber
        im = Image.open(ORDNER / t["datei"]).convert("RGBA")
        s = im.width / t["b"]
        teil = im.transform(aus.size, Image.Transform.AFFINE,
                            (s / f, 0, (x0 - t["x"]) * s, 0, s / f, (y0 - t["y"]) * s), Image.Resampling.BICUBIC)
        aus.paste(teil, (0, 0), teil)
    return aus


def zeichnung(datei, x, y, b, h):
    """Setzt ein Wahrzeichen als verschachteltes SVG an die richtige Stelle."""
    s = (ORDNER / datei).read_text(encoding="utf-8")
    kopf, rest = re.match(r"\s*<svg([^>]*)>(.*)", s, re.S).groups()
    kopf = re.sub(r'\s(xmlns|width|height)="[^"]*"', "", kopf)
    return f'<svg x="{x:.1f}" y="{y:.1f}" width="{b}" height="{h:.1f}"{kopf}>{rest.strip()}'


def fassung(d, v):
    g, mit_zeichen = d["grundkarte"], d["ansicht"].get("wahrzeichen", True)
    B, H, iw = v["b"], v["h"], v["icon"]
    haupt, neben, _ = verteilen(d["karten"], g)
    hin = lambert(g["projektion"])

    # Ausschnitt: alle Gebiete in die freie Fläche einpassen, aber nicht beliebig nah heran
    alle = [p for k in haupt for r in ringe(k, hin) for p in r]
    ux0, uy0 = min(p[0] for p in alle), min(p[1] for p in alle)
    ux1, uy1 = max(p[0] for p in alle), max(p[1] for p in alle)
    fx0, fy0, fx1, fy1 = v["frei"]
    w = g["bilder"][0]                                       # Rand der Reliefkarte: nie darüber hinaus
    k = max(min((fx1 - fx0) / (ux1 - ux0), (fy1 - fy0) / (uy1 - uy0), 1.2), B / w["b"], H / w["h"])
    tx, ty = (fx0 + fx1) / 2 - k * (ux0 + ux1) / 2, (fy0 + fy1) / 2 - k * (uy0 + uy1) / 2
    tx = min(max(tx, B - k * (w["x"] + w["b"])), -k * w["x"])
    ty = min(max(ty, H - k * (w["y"] + w["h"])), -k * w["y"])
    proj = lambda lon, lat: (lambda p: (p[0] * k + tx, p[1] * k + ty))(hin(lon, lat))

    t = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {B} {H}" width="{B}" height="{H}">',
         f'<image width="{B}" height="{H}" href="{als_daten(relief(g, -tx / k, -ty / k, B / k, H / k, round(B * 1.6)))}"/>']

    # Ammonit (leicht gedreht, am linken Rand angeschnitten)
    ax, ay, ab = v["ammonit"]
    a = Image.open(AMMONIT)
    ah = ab * a.height / a.width
    a = a.resize((ab * 2, round(ah * 2)), Image.Resampling.LANCZOS)
    t.append(f'<image x="{ax}" y="{ay}" width="{ab}" height="{ah:.0f}" transform="rotate(-14 {ax + ab / 2} {ay + ah / 2:.0f})" href="{als_daten(a, 82)}"/>')

    gebiete = []
    for q in haupt:
        rs = ringe(q, proj)
        t.append(f'<path d="{pfad(rs)}" fill="{ROT}" fill-opacity=".42" stroke="{ROT_RAND}" stroke-width="1.2"/>')
        pts = [p for r in rs for p in r]
        hint = q.get("neben")
        gebiete.append({"id": q["id"], "c": proj(*q["zentrum"]), "pts": pts[::max(1, len(pts) // 24)], "datei": q.get("wahrzeichen"),
                        "hint": [(hint[0] * m, hint[1] * m) for m in (k, iw / 104, iw / 104 * .8)] if hint else None})

    # Nebenkarten unten rechts nebeneinander, die erste ganz rechts
    nx, ny, nb = v["neben"]
    kasten, gesperrt = [], [v["schild"], (ax, ay, ax + ab * .92, ay + ah * .92)]
    for nk in g["nebenkarten"]:
        if nk["id"] not in neben:
            continue
        f = nb / nk["b"]
        nh = nk["h"] * f
        im = Image.open(ORDNER / nk["datei"]).convert("RGB")
        kasten.append(f'<g transform="translate({nx} {ny})"><image width="{nb}" height="{nh:.0f}" href="{als_daten(im)}"/><g transform="scale({f:.4f})">')
        np_ = plattkarte(nk)
        for q in neben[nk["id"]]:
            kasten.append(f'<path d="{pfad(ringe(q, np_))}" fill="{ROT}" fill-opacity=".5" stroke="{ROT_RAND}" stroke-width="1.4"/>')
        kasten.append("</g>")
        if mit_zeichen and len(neben[nk["id"]]) == 1 and neben[nk["id"]][0].get("wahrzeichen"):
            ib = round(nb * .47)
            kasten.append(zeichnung(neben[nk["id"]][0]["wahrzeichen"], nb * .06, nh * .24, ib, ib * 2 / 3))
        kasten.append(f'<rect width="{nb}" height="{nh:.0f}" fill="none" stroke="{HELL}" stroke-width="3"/></g>')
        gesperrt.append((nx - 6, ny - 6, nx + nb + 6, ny + nh + 6))
        nx -= nb + 14

    if mit_zeichen:
        ih = iw * 2 / 3
        platz = platzieren([x for x in gebiete if x["datei"]], iw, ih, (B, H), gesperrt)
        for x in gebiete:                                    # gestrichelte Linie vom Gebiet zum Wahrzeichen
            if x["id"] in platz:
                (cx, cy), (px, py) = x["c"], platz[x["id"]]
                dx, dy = cx - px, cy - py
                r = math.hypot(dx / (iw * .56), dy / (ih * .6))
                if r > 1.12:
                    t.append(f'<path d="M{cx:.0f} {cy:.0f}L{px + dx / r:.0f} {py + dy / r:.0f}" fill="none" stroke="{ROT}" stroke-width="2" stroke-dasharray="6 5"/>')
        for x in gebiete:
            if x["id"] in platz:
                px, py = platz[x["id"]]
                t.append(zeichnung(x["datei"], px - iw / 2, py - ih / 2, iw, ih))
        weg = [x["id"] for x in gebiete if x["id"] not in platz]
        if weg:
            print(f"  {v['datei']}: ohne Wahrzeichen (kein Platz oder keine Zeichnung): {', '.join(weg)}")
    t += kasten + ["</svg>"]
    (ORDNER / v["datei"]).write_text("\n".join(t), encoding="utf-8")
    print(f"Geschrieben: {v['datei']} ({(ORDNER / v['datei']).stat().st_size / 1024:.0f} KB)")


def zeichnen():
    text = DATEN.read_text(encoding="utf-8")
    d = json.loads(text.split("=", 1)[1].strip().rstrip(";"))
    for v in FASSUNGEN:
        fassung(d, v)


if __name__ == "__main__":
    zeichnen()
