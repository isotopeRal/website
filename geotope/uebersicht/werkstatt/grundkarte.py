# -*- coding: utf-8 -*-
"""
Werkstatt: Reliefbilder der Führerkarte neu rechnen
===================================================

Dieses Skript läuft NICHT beim Veröffentlichen. Es wird nur gebraucht, wenn
die Reliefkarte anders aussehen soll oder ein Führer außerhalb Europas
dazukommt und eine eigene Nebenkarte braucht (wie Südafrika).

Es erzeugt im Ordner ../karte/:
  europa.webp         ganz Europa, 1 Pixel je Karteneinheit (rund 2 km)
  mitteleuropa.webp   Mitteleuropa doppelt so fein, Ränder weich auslaufend
  suedafrika.webp     Nebenkarte

Neue Nebenkarte anlegen
-----------------------
  1. In fuehrer.json unter "grundkarte" → "nebenkarten" einen Eintrag nach dem
     Muster von Südafrika ergänzen: Mitte (lat0, lon0) und km_je_einheit so
     wählen, dass das Gebiet in 300 x 200 Einheiten passt.
  2. Dieses Skript starten: python grundkarte.py <Ordner mit den Rohdaten>
     Die Projektion liest es aus fuehrer.json, Bild und Gebiete passen also
     immer zusammen.

Rohdaten (alle gemeinfrei), vorher in einen Ordner herunterladen
----------------------------------------------------------------
  earth-topography-10arcmin.nc         Höhen und Meerestiefen ETOPO1, gerechnet am
                                       ICGEM des GFZ (github.com/fatiando-data)
  ne_50m_land.geojson                  Natural Earth 1:50 Mio.
  ne_50m_lakes.geojson                 (github.com/nvkelso/natural-earth-vector)
  ne_50m_rivers_lake_centerlines.geojson

Benötigt: numpy, scipy, h5py, opencv-python, contourpy
"""

import json
import math
import sys
from pathlib import Path

import contourpy
import cv2
import h5py
import numpy as np
from scipy.ndimage import map_coordinates

ORDNER = Path(__file__).resolve().parent.parent          # geotope/uebersicht/


# --------------------------------------------------------------------------- #
# Projektionen: hin = Länge/Breite → Karteneinheit, zurueck = umgekehrt
# --------------------------------------------------------------------------- #
class Lambert:
    """Winkeltreue Kegelprojektion für die Europakarte."""

    def __init__(self, p):
        r = math.radians
        self.n = math.log(math.cos(r(p["p1"])) / math.cos(r(p["p2"]))) / math.log(
            math.tan(math.pi / 4 + r(p["p2"]) / 2) / math.tan(math.pi / 4 + r(p["p1"]) / 2))
        self.f = math.cos(r(p["p1"])) * math.tan(math.pi / 4 + r(p["p1"]) / 2) ** self.n / self.n
        self.r0 = self.f / math.tan(math.pi / 4 + r(p["lat0"]) / 2) ** self.n
        self.l0, self.k = r(p["lon0"]), 6371 / p["km_je_einheit"]
        self.x0, self.y0 = p["x0"], p["y0"]

    def hin(self, lon, lat):
        rho = self.f / np.tan(np.pi / 4 + np.radians(lat) / 2) ** self.n
        th = self.n * (np.radians(lon) - self.l0)
        return self.x0 + self.k * rho * np.sin(th), self.y0 - self.k * (self.r0 - rho * np.cos(th))

    def zurueck(self, x, y):
        a, b = (x - self.x0) / self.k, self.r0 + (y - self.y0) / self.k
        rho, th = np.hypot(a, b), np.arctan2(a, b)
        return (np.degrees(th / self.n + self.l0),
                np.degrees(2 * np.arctan((self.f / rho) ** (1 / self.n)) - np.pi / 2))


class Plattkarte:
    """Einfache Projektion für kleine Nebenkarten; die Mitte liegt in der Bildmitte."""

    def __init__(self, nk):
        self.k = 111.2 / nk["km_je_einheit"]
        self.c = math.cos(math.radians(nk["lat0"]))
        self.lat0, self.lon0, self.mx, self.my = nk["lat0"], nk["lon0"], nk["b"] / 2, nk["h"] / 2

    def hin(self, lon, lat):
        return (self.mx + (np.asarray(lon) - self.lon0) * self.k * self.c,
                self.my - (np.asarray(lat) - self.lat0) * self.k)

    def zurueck(self, x, y):
        return (x - self.mx) / self.k / self.c + self.lon0, self.lat0 - (y - self.my) / self.k


# --------------------------------------------------------------------------- #
# Zeichnen
# --------------------------------------------------------------------------- #
def bgr(*rgb):
    """Farbe als Rot, Grün, Blau angeben; OpenCV erwartet sie umgekehrt."""
    return np.array(rgb[::-1], np.float32)


def rendern(roh, proj, x0, y0, b, h, fein, abstand):
    """
    Zeichnet den Ausschnitt ab (x0, y0) mit b x h Karteneinheiten.
    fein: Pixel je Einheit, abstand: Höhenlinienabstand in Metern.
    """
    bh, bb = h * fein, b * fein
    hin = lambda lon, lat: tuple(v - o for v, o in zip(proj.hin(lon, lat), (x0, y0)))

    # 1. Höhe an jedem Bildpunkt aus dem Höhenraster ablesen
    with h5py.File(roh / "earth-topography-10arcmin.nc") as f:
        z = np.array(f["topography"], np.float32)
        lat, lon = np.array(f["latitude"]), np.array(f["longitude"])
    ys, xs = np.mgrid[0:bh, 0:bb].astype(np.float32)
    lo, la = proj.zurueck(xs / fein + x0, ys / fein + y0)
    hoehe = map_coordinates(z, [(la - lat[0]) / (lat[1] - lat[0]), (lo - lon[0]) / (lon[1] - lon[0])],
                            order=3, mode="nearest").astype(np.float32)

    # 2. Land und Seen als Masken, dazu ihre Umrisse
    def maske(datei):
        m, linien = np.zeros((bh, bb), np.uint8), []
        for g in json.loads((roh / datei).read_text(encoding="utf-8"))["features"]:
            geo = g["geometry"]
            for poly in ([geo["coordinates"]] if geo["type"] == "Polygon" else geo["coordinates"]):
                rs = []
                for ring in poly:
                    a = np.array(ring)
                    if a[:, 1].max() < -60:                    # Antarktis weglassen
                        continue
                    a = np.clip(a, [-60, -55], [75, 80])
                    x, y = hin(a[:, 0], a[:, 1])
                    rs.append(np.round(np.c_[x, y] * fein * 16).astype(np.int32))
                if not rs:
                    continue
                q = np.vstack(rs) // 16
                if q[:, 0].max() < 0 or q[:, 1].max() < 0 or q[:, 0].min() > bb or q[:, 1].min() > bh:
                    continue                                   # liegt neben dem Bild
                t = np.zeros_like(m)
                cv2.fillPoly(t, rs, 255, cv2.LINE_AA, 4)
                m = np.maximum(m, t)
                linien += rs
        return m, linien

    land, kueste = maske("ne_50m_land.geojson")
    seen, ufer = maske("ne_50m_lakes.geojson")

    # 3. Schummerung: Licht aus Nordwest
    glatt = cv2.GaussianBlur(np.maximum(hoehe, 0), (0, 0), 1.1 * fein)
    gy, gx = np.gradient(glatt)
    s = 0.11 / fein
    nx, ny = -gx * s, -gy * s
    licht = np.clip((nx * -0.55 + ny * -0.55 + 0.63) / np.sqrt(nx * nx + ny * ny + 1) - 0.63, -0.5, 0.45)

    # 4. Landfarbe nach Höhe, Meer in Tiefenstufen
    t = np.clip(hoehe / 2600, 0, 1)[..., None]
    farbe = bgr(42, 46, 44) * (1 - t) + bgr(104, 96, 86) * t
    g = np.clip(1 - np.abs(hoehe - 350) / 500, 0, 1)[..., None] * 0.35
    farbe = (farbe * (1 - g) + bgr(40, 54, 38) * g) * (1 + licht[..., None] * 1.25)
    tiefe = np.clip(-cv2.GaussianBlur(hoehe, (0, 0), 3 * fein), 0, 4000)
    stufe = np.digitize(tiefe, [40, 100, 200, 500, 1000, 2000, 3000]) / 7.0
    meer = bgr(48, 74, 98) + (bgr(22, 36, 52) - bgr(48, 74, 98)) * stufe[..., None]
    a = (land / 255.0)[..., None]
    bild = meer * (1 - a) + farbe * a
    innen = cv2.GaussianBlur(land, (0, 0), 7 * fein).astype(np.float32) / 255   # Saum an der Küste
    bild = np.where(a > 0.5, bild * (0.82 + 0.18 * np.clip(innen * 1.6 - 0.6, 0, 1))[..., None],
                    bild * (1 + 0.38 * innen[..., None]))
    see = (seen / 255.0 * (land / 255.0))[..., None]
    bild = np.clip(bild * (1 - see) + bgr(54, 84, 112) * see, 0, 255).astype(np.uint8)

    def auftragen(m, farbe, deckung):
        nonlocal bild
        k = (m / 255.0 * deckung)[..., None]
        bild = (bild * (1 - k) + farbe * k).astype(np.uint8)

    # 5. Höhenlinien in Ocker, jede vierte kräftiger
    duenn, dick = np.zeros((bh, bb), np.uint8), np.zeros((bh, bb), np.uint8)
    cg = contourpy.contour_generator(z=cv2.GaussianBlur(np.maximum(hoehe, 0), (0, 0), 0.8 * fein)[::2, ::2])
    for stufe_m in range(abstand, 4500, abstand):
        for l in cg.lines(stufe_m):
            if len(l) >= 26:                                   # winzige Kringel weglassen
                cv2.polylines(dick if stufe_m % (abstand * 4) == 0 else duenn,
                              [np.round(l * 32).astype(np.int32)], False, 255, max(1, fein // 2), cv2.LINE_AA, 4)
    auftragen(cv2.min(duenn, land), bgr(201, 164, 112), 0.36)
    auftragen(cv2.min(dick, land), bgr(201, 164, 112), 0.62)

    # 6. Flüsse und Küsten
    fluss = np.zeros((bh, bb), np.uint8)
    for g in json.loads((roh / "ne_50m_rivers_lake_centerlines.geojson").read_text(encoding="utf-8"))["features"]:
        geo = g["geometry"]
        for q in ([] if not geo else [geo["coordinates"]] if geo["type"] == "LineString" else geo["coordinates"]):
            q = np.array(q)
            if q[:, 0].max() < -60 or q[:, 0].min() > 75 or q[:, 1].max() < -55:
                continue
            x, y = hin(q[:, 0], q[:, 1])
            cv2.polylines(fluss, [np.round(np.c_[x, y] * fein * 16).astype(np.int32)], False, 255,
                          max(1, round(0.9 * fein)), cv2.LINE_AA, 4)
    auftragen(cv2.min(fluss, land), bgr(127, 178, 204), 0.5)
    rand = np.zeros((bh, bb), np.uint8)
    cv2.polylines(rand, kueste, True, 255, max(1, round(0.8 * fein)), cv2.LINE_AA, 4)
    cv2.polylines(rand, ufer, True, 255, max(1, fein // 2), cv2.LINE_AA, 4)
    auftragen(rand, bgr(127, 178, 204), 0.75)
    return bild


def hell(bild):
    """
    Färbt das gerechnete Bild auf die helle Palette der Website um: Land fast weiß
    mit feiner Schummerung, Gewässer hellblau, Höhenlinien bräunlich.
    """
    b, g, r = (bild[..., i].astype(np.float32) for i in range(3))
    L = 0.3 * r + 0.59 * g + 0.11 * b
    wasser = np.clip((b - r - 14) / 16, 0, 1)[..., None]
    land = np.clip(226 + (L - 50) * 0.95, 120, 252)[..., None] * bgr(1, 0.995, 0.975)
    see = np.dstack([232 + (L - 55) * 0.2, 216 + (L - 55) * 0.35, 190 + (L - 55) * 0.55])
    return np.clip(land * (1 - wasser) + see * wasser, 0, 255).astype(np.uint8)


def weicher_rand(bild, breite=120):
    """Lässt die Bildränder durchsichtig auslaufen, damit man keine Naht zum groben Bild sieht."""
    h, b = bild.shape[:2]
    zum_rand = lambda n: np.minimum(np.arange(n), np.arange(n)[::-1])
    a = np.clip(np.minimum(zum_rand(h)[:, None], zum_rand(b)[None, :]) / breite, 0, 1)
    return np.dstack([bild, (a * 255).astype(np.uint8)])


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    roh = Path(sys.argv[1])
    g = json.loads((ORDNER / "fuehrer.json").read_text(encoding="utf-8"))["grundkarte"]
    ausgabe = []
    for i, t in enumerate(g["bilder"]):                        # erst grob, dann fein
        im = rendern(roh, Lambert(g["projektion"]), t["x"], t["y"], t["b"], t["h"], 1 if i == 0 else 2, 200)
        ausgabe.append((t["datei"], im if i == 0 else weicher_rand(im)))
    for nk in g["nebenkarten"]:
        ausgabe.append((nk["datei"], rendern(roh, Plattkarte(nk), 0, 0, nk["b"], nk["h"], 2, 300)))
    for datei, im in ausgabe:
        ziel = ORDNER / datei
        # Nachtschicht: das Bild wie gerechnet; Tagschicht: hell umgefärbt (Durchsichtigkeit der Ränder bleibt)
        nacht = ziel.parent / "nacht" / ziel.name
        nacht.parent.mkdir(exist_ok=True)
        cv2.imwrite(str(nacht), im, [cv2.IMWRITE_WEBP_QUALITY, 80])
        im = np.dstack([hell(im[..., :3]), im[..., 3:]])
        cv2.imwrite(str(ziel), im, [cv2.IMWRITE_WEBP_QUALITY, 80])
        print(f"Geschrieben: {datei} ({ziel.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
