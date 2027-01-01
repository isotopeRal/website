# -*- coding: utf-8 -*-
"""
Heutige Geotope für den Schweden-Führer
=======================================

Was das Skript macht
--------------------
Die SGU (Schwedens Geologischer Dienst) veröffentlicht ihre „Geologiskt intressanta
platser“ als GeoPackage (Lizenz CC0). Dieses Skript liest die Datei und die deutschen
Übersetzungen aus geotope_de.json und schreibt beides zusammen nach geotope.js.
Diese Datei lädt die Seite schweden/index.html.

So geht es
----------
  1. Datei herunterladen (Link im Browser öffnen):
     https://resource.sgu.se/data/oppnadata/geologisk-mangfald/geologiskt-intressanta-platser/geologiskt-intressanta-platser.gpkg
  2. python3 geotope_umwandeln.py geologiskt-intressanta-platser.gpkg
  3. geotope.js hochladen.

Kommen bei der SGU neue Geotope dazu, erscheinen sie zuerst mit dem schwedischen Text.
Das Skript nennt ihre Nummern; die Übersetzung trägt man in geotope_de.json nach
(gleicher Aufbau wie die vorhandenen Einträge) und startet das Skript noch einmal.

Es braucht nur Python 3, keine zusätzlichen Pakete.
"""
import json
import math
import re
import sqlite3
import struct
import sys
from pathlib import Path

def sweref_zu_wgs(nord, ost):
    """Rechnet SWEREF 99 TM (EPSG:3006) in Breite und Länge um (Formeln von Lantmäteriet)."""
    a, f = 6378137.0, 1 / 298.257222101
    e2 = f * (2 - f)
    n = f / (2 - f)
    a_ = a / (1 + n) * (1 + n**2 / 4 + n**4 / 64)
    d1 = n / 2 - 2 * n**2 / 3 + 37 * n**3 / 96
    d2 = n**2 / 48 + n**3 / 15
    d3 = 17 * n**3 / 480
    xi, eta = nord / (0.9996 * a_), (ost - 500000) / (0.9996 * a_)
    x = xi - sum(d * math.sin(2 * k * xi) * math.cosh(2 * k * eta) for k, d in ((1, d1), (2, d2), (3, d3)))
    y = eta - sum(d * math.cos(2 * k * xi) * math.sinh(2 * k * eta) for k, d in ((1, d1), (2, d2), (3, d3)))
    phi = math.asin(math.sin(x) / math.cosh(y))
    lam = math.atan(math.sinh(y) / math.cos(x))
    s2 = math.sin(phi) ** 2
    A = e2 + e2**2 + e2**3 + e2**4
    B = -(7 * e2**2 + 17 * e2**3 + 30 * e2**4) / 6
    C = (224 * e2**3 + 889 * e2**4) / 120
    D = -(4279 * e2**4) / 1260
    breite = phi + math.sin(phi) * math.cos(phi) * (A + B * s2 + C * s2**2 + D * s2**3)
    return math.degrees(breite), 15 + math.degrees(lam)


def mitte(blob):
    """Mitte einer Geometrie aus dem GeoPackage: der Punkt selbst oder die Mitte des umschließenden Rechtecks."""
    ordnung = "<" if blob[3] & 1 else ">"
    laenge = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(blob[3] >> 1) & 7]
    wkb = blob[8 + laenge:]

    # Alle Koordinaten der Geometrie einsammeln (Punkt, Linie, Fläche und die Mehrfach-Formen davon)
    punkte = []

    def lesen(i):
        o = "<" if wkb[i] == 1 else ">"
        typ = struct.unpack_from(o + "I", wkb, i + 1)[0]
        i += 5
        dim = 2 + (1 if typ // 1000 in (1, 2) else 2 if typ // 1000 == 3 else 0)
        art = typ % 1000

        def folge(i, n):
            for _ in range(n):
                punkte.append(struct.unpack_from(o + "2d", wkb, i))
                i += 8 * dim
            return i

        if art == 1:
            return folge(i, 1)
        n = struct.unpack_from(o + "I", wkb, i)[0]
        i += 4
        if art == 2:
            return folge(i, n)
        for _ in range(n):
            if art == 3:
                m = struct.unpack_from(o + "I", wkb, i)[0]
                i = folge(i + 4, m)
            else:
                i = lesen(i)
        return i

    lesen(0)
    xs, ys = [p[0] for p in punkte], [p[1] for p in punkte]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def sauber(text):
    """Räumt Leerzeichen auf; Zeilenumbrüche der SGU bleiben als Absätze erhalten."""
    absaetze = [re.sub(r"[ \t\xa0]+", " ", a).strip() for a in re.split(r"\s*\n\s*", text or "")]
    return "\n".join(a for a in absaetze if a)


def eintrag(r, la, lo, de):
    """Baut aus einer Zeile der SGU-Tabelle (r) und der Übersetzung (de) einen Eintrag für die Seite."""
    kurz_sv, lang_sv = sauber(r.get("sammanfattande_beskrivning_sve")), sauber(r.get("geologisk_beskrivning"))
    # Oft steht derselbe Text in beiden Feldern, dann genügt einer
    gleich = kurz_sv.split() == lang_sv.split() or not lang_sv
    original = [kurz_sv] if gleich else [t for t in (kurz_sv, lang_sv) if t]
    g = {
        "i": r["plats_id"].strip("{}"),                 # Nummer der SGU
        "n": de.get("name") or r["platsens_namn"].strip(),   # Name auf Deutsch
        "la": round(la, 5), "lo": round(lo, 5),
        "c": (r.get("kommun") or "").replace(" | ", ", "),   # Gemeinde
        "l": (r.get("lan") or "").replace(" | ", ", "),      # Provinz (län)
        "th": r.get("geologiskt_tema") or "",
        "pi": r.get("primart_intresse") or "",
        "s": r.get("skyddsform") or "",
        "sv": original,                                 # schwedischer Originaltext
    }
    if g["n"] != r["platsens_namn"].strip():
        g["o"] = r["platsens_namn"].strip()             # Name bei der SGU
    if de:
        # Gibt es eine Kurzfassung, steht sie im Steckbrief und der ganze Text im Fenster
        g["b"] = de.get("kurz") or de["text"].replace(" ¶ ", "\n")
        if de.get("kurz"):
            g["v"] = de["text"].replace(" ¶ ", "\n")
        for ziel, feld in (("z", "zugang"), ("r", "vorsicht"), ("a", "alter"), ("t", "art"), ("e", "alter_kuerzel")):
            if de.get(feld):
                g[ziel] = de[feld]
        if de.get("betrieb"):
            g["w"] = 1
    # Fotos liegen auf dem Server der SGU; fremde Bilder (Luftbild von Google) bleiben draußen
    fotos = []
    for n in "123":
        adresse, wer = (r.get("bild" + n) or "").strip(), (r.get("fotograf" + n) or "").strip()
        if adresse.startswith("https://resource.sgu.se/") and "Google" not in wer:
            fotos.append([adresse, de.get("bild" + n) or sauber(r.get("bildtext" + n)), wer or "SGU"])
    if fotos:
        g["f"] = fotos
    return g


def main(datei):
    ordner = Path(__file__).resolve().parent
    uebersetzt = json.loads((ordner / "geotope_de.json").read_text(encoding="utf-8"))
    db = sqlite3.connect(f"file:{Path(datei).resolve()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    liste, stand = [], ""
    # Die „enkel“-Tabellen der Datei enthalten dieselben Orte mit weniger Feldern und werden nicht gebraucht
    for t in ("geoplats_punkt", "geoplats_yta"):
        geom = db.execute("select column_name from gpkg_geometry_columns where table_name=?", (t,)).fetchone()[0]
        stand = max(stand, db.execute("select last_change from gpkg_contents where table_name=?", (t,)).fetchone()[0][:10])
        for z in db.execute(f'select * from "{t}"'):
            r = dict(z)
            ost, nord = mitte(r.pop(geom))
            la, lo = sweref_zu_wgs(nord, ost)
            de = uebersetzt.get(r["plats_id"], {})
            if not de:
                print("Noch ohne Übersetzung:", r["plats_id"], r["platsens_namn"])
            liste.append(eintrag(r, la, lo, de))
    liste.sort(key=lambda g: (-g["la"], g["lo"]))
    ziel = ordner / "geotope.js"
    ziel.write_text(
        "// Heutige Geotope der SGU („Geologiskt intressanta platser“, CC0), erzeugt von geotope_umwandeln.py\n"
        "window.SV_GEOTOPE=" + json.dumps({"stand": stand, "items": liste}, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8")
    print(f"{len(liste)} Geotope geschrieben (Datenstand {stand}): {ziel}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Aufruf: python3 geotope_umwandeln.py geologiskt-intressanta-platser.gpkg")
    main(sys.argv[1])
