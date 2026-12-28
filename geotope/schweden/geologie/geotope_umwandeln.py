# -*- coding: utf-8 -*-
"""
Heutige Geotope für den Schweden-Führer
=======================================

Was das Skript macht
--------------------
Die SGU (Schwedens Geologischer Dienst) veröffentlicht ihre „Geologiskt intressanta
platser“ als GeoPackage (Lizenz CC0). Dieses Skript liest die Datei, behält nur die
Geotope in den Gebieten des Führers und schreibt sie nach geotope.js. Die Seite zeigt
sie dann sofort an und muss sie nicht mehr beim Besuch von der SGU laden.

So geht es
----------
  1. Datei herunterladen (Link im Browser öffnen):
     https://resource.sgu.se/data/oppnadata/geologisk-mangfald/geologiskt-intressanta-platser/geologiskt-intressanta-platser.gpkg
  2. python3 geotope_umwandeln.py geologiskt-intressanta-platser.gpkg
  3. geotope.js hochladen.

Es braucht nur Python 3, keine zusätzlichen Pakete.
"""
import json
import math
import sqlite3
import struct
import sys
from datetime import date
from pathlib import Path

# Gebiete des Führers: [West, Süd, Ost, Nord] – Schonen, Västergötland und Närke, Dalarna, Jämtland
GEBIETE = [(12.38, 55.25, 14.95, 56.55), (12.35, 58.0, 15.6, 59.25), (13.9, 60.5, 15.75, 61.45), (13.3, 62.4, 15.3, 63.75)]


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


def main(datei):
    db = sqlite3.connect(f"file:{Path(datei).resolve()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    tabellen = [r[0] for r in db.execute("select table_name from gpkg_contents where data_type='features'")]
    # Die vollständigen Tabellen benutzen; die „enkel“-Fassungen enthalten dieselben Orte mit weniger Feldern
    tabellen = [t for t in tabellen if "enkel" not in t] or tabellen
    eintraege = {}
    for t in tabellen:
        geom = db.execute("select column_name from gpkg_geometry_columns where table_name=?", (t,)).fetchone()[0]
        for z in db.execute(f'select * from "{t}"'):
            r = {k.lower(): z[k] for k in z.keys()}
            if not z[geom] or not r.get("platsens_namn"):
                continue
            ost, nord = mitte(z[geom])
            la, lo = sweref_zu_wgs(nord, ost)
            if not any(w <= lo <= e and s <= la <= n for w, s, e, n in GEBIETE):
                continue
            nr = str(r.get("plats_id") or f"{t}-{r.get('id', '')}")
            en, sv = r.get("sammanfattande_beskrivning_eng") or "", r.get("sammanfattande_beskrivning_sve") or ""
            eintraege[nr] = {
                "i": nr, "n": r["platsens_namn"].strip(), "la": round(la, 5), "lo": round(lo, 5), "c": r.get("kommun") or "",
                "th": r.get("geologiskt_tema") or "", "pi": r.get("primart_geologiskt_intresse") or r.get("primart_intresse") or "",
                "s": r.get("skyddsform") or "", "en": en.strip(), "sv": "" if en.strip() else sv.strip(),
            }
    liste = sorted(eintraege.values(), key=lambda g: -g["la"])
    if not liste:
        sys.exit("Keine Geotope gefunden – ist es die richtige Datei?")
    ziel = Path(__file__).resolve().parent / "geotope.js"
    ziel.write_text(
        "// Heutige Geotope der SGU („Geologiskt intressanta platser“, CC0), erzeugt von geotope_umwandeln.py\n"
        "window.SV_GEOTOPE=" + json.dumps({"stand": date.today().isoformat(), "items": liste}, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8")
    print(f"{len(liste)} Geotope geschrieben: {ziel}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Aufruf: python3 geotope_umwandeln.py geologiskt-intressanta-platser.gpkg")
    main(sys.argv[1])
