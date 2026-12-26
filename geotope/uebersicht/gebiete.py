# -*- coding: utf-8 -*-
"""
Gebietsumrisse für die Übersichtskarte der geologischen Führer
==============================================================

Was das Skript macht
--------------------
Die Übersichtskarte (geotope/index.html, die Einstiegsseite) zeigt für jede Karte
(Sachsen, Kampanien, Pommern …) die Fläche, die ihre Führer abdecken.
Diese Fläche wird nicht von Hand gezeichnet, sondern aus den Lokalitäten
selbst berechnet:

  1. Alle Punkte aller Führer einer Karte werden eingesammelt.
  2. Um jeden Punkt wird ein Kreis gelegt (Standard 6 km Radius).
  3. Die Kreise werden vereinigt und Lücken bis etwa 30 km geschlossen
     („morphologisches Schließen“: erst weit aufblähen, dann wieder
     genauso weit schrumpfen). Weit entfernte Punktgruppen – etwa Danzig
     im Pommern-Führer – bleiben so als eigene Fläche erhalten.
  4. Der Umriss wird vereinfacht, damit die Datei klein bleibt.

Ergebnis ist die Datei fuehrer.js im selben Ordner. Sie enthält die
Angaben aus fuehrer.json, die Umrisse und die Zahl der Lokalitäten.
Auch die kleine Karte auf der Startseite entsteht daraus (optimize/teile.py).

Einen neuen Führer hinzufügen
-----------------------------
  1. In fuehrer.json einen Eintrag ergänzen (neue Karte oder neuer Führer
     in einer bestehenden Karte) und unter "punkte" angeben, wo dessen
     Koordinaten liegen (siehe PUNKTQUELLEN unten). Alle Pfade sind relativ
     zum Ordner geotope/, z. B. "kampanien/index.html".
  2. Hochladen. Der GitHub-Actions-Workflow (deploy.yml) führt dieses
     Skript bei jedem Push selbst aus. Wer die Seite vorher lokal ansehen
     will, startet es von Hand: python geotope/uebersicht/gebiete.py
  3. Der Ausschnitt der Übersichtskarte passt sich von selbst an.

Angaben für die Darstellung (alle freiwillig, je Karte in fuehrer.json;
Bildpfade relativ zum Ordner geotope/uebersicht/):
  "kurzname"     Name auf der Karte, falls "name" zu lang ist
  "kurztitel"    kurzer Titel im Steckbrief
  "kurztext"     ein Satz im Steckbrief (sonst wird "text" genommen)
  "wahrzeichen"  gezeichnetes Bildchen, SVG im Format 120 x 80; ohne Angabe
                 steht nur der Name beim Gebiet
  "neben"        [rechts, unten]: Wunschplatz des Wahrzeichens neben der
                 Gebietsmitte; ohne Angabe sucht die Karte selbst einen Platz
  "bild"         {"datei": …, "text": Bildunterschrift, "foto": true/false}
Liegt ein Gebiet außerhalb Europas, braucht es ein eigenes Kästchen unter
"grundkarte" → "nebenkarten" (siehe werkstatt/grundkarte.py). Fehlt es, steht
der Führer trotzdem in der Liste, nur eben nicht auf der Karte.

Benötigt: Python 3.9+ und das Paket shapely (pip install shapely).

PUNKTQUELLEN – so findet das Skript die Koordinaten
---------------------------------------------------
  {"datei": "x.json", "liste": "rows", "lat": "lat", "lon": "lon"}
      JSON-Datei; "liste" ist der Schlüssel, unter dem die Liste der
      Lokalitäten steht (weglassen, wenn die Datei selbst die Liste ist).
  {"datei": "x.html", "skript": "geodata", ...}
      JSON, das in einer HTML-Seite in <script id="geodata"
      type="application/json"> eingebettet ist.
  {"datei": "x.csv", "lat": "lat", "lon": "lon"}
      CSV-Datei mit Spalten für Breite und Länge (Trenner , oder ;).
  {"koordinaten": [[lon, lat], [lon, lat], ...]}
      Punkte direkt im Eintrag, z. B. für einen Führer ohne eigene Datei.
  Zusätzlich möglich: "ohne": {"feld": "wert"} – Zeilen mit diesem Wert
  werden übersprungen (in Sachsen die nur auf TK-Blatt genauen Punkte).

Feinsteuerung je Karte (optional, in fuehrer.json):
  "radius_km"       Kreis um jeden Punkt            (Standard 6)
  "schliessen_km"   Lücken bis zum Doppelten schließen (Standard 15)
  "vereinfachen_km" Toleranz der Vereinfachung      (Standard 0.8)
"""

import csv
import json
import math
import re
import sys
from datetime import date
from pathlib import Path

try:
    from shapely.geometry import MultiPoint, MultiPolygon, Polygon, mapping
    from shapely.geometry.polygon import orient
    from shapely.ops import unary_union
except ImportError:
    sys.exit("Das Paket shapely fehlt. Bitte installieren: pip install shapely")

# Ordner, in dem dieses Skript liegt (geotope/uebersicht/)
ORDNER = Path(__file__).resolve().parent
# Alle Pfade in fuehrer.json beziehen sich auf den Ordner geotope/, in dem auch die Übersichtsseite liegt
BASIS = ORDNER.parent
REGISTER = ORDNER / "fuehrer.json"
AUSGABE = ORDNER / "fuehrer.js"

# Standardwerte für die Umrissberechnung (in Kilometern)
STANDARD = {"radius_km": 6.0, "schliessen_km": 15.0, "vereinfachen_km": 0.8}

# Mittlere Länge eines Breitengrads in km (genau genug für Umrisse)
KM_JE_GRAD = 111.2


# --------------------------------------------------------------------------- #
# Punkte einlesen
# --------------------------------------------------------------------------- #
def zahl(wert):
    """Wandelt eine Koordinate in eine Zahl um (auch mit Komma); None, wenn leer."""
    if wert is None or wert == "":
        return None
    try:
        return float(str(wert).replace(",", "."))
    except ValueError:
        return None


def zeilen_aus_quelle(q: dict):
    """Liefert die Lokalitäten einer Punktquelle als Liste von Wörterbüchern."""
    if "koordinaten" in q:
        return [{"lon": p[0], "lat": p[1]} for p in q["koordinaten"]]

    pfad = (BASIS / q["datei"]).resolve()
    if not pfad.exists():
        raise FileNotFoundError(f"Datei nicht gefunden: {pfad}")
    text = pfad.read_text(encoding="utf-8")

    if pfad.suffix.lower() == ".csv":
        # Trennzeichen selbst erkennen (Komma oder Semikolon)
        trenner = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
        return list(csv.DictReader(text.splitlines(), delimiter=trenner))

    if "skript" in q:
        # JSON aus einem <script id="…" type="application/json">-Block einer HTML-Seite holen
        muster = r'<script id="%s" type="application/json">(.*?)</script>' % re.escape(q["skript"])
        treffer = re.search(muster, text, re.S)
        if not treffer:
            raise ValueError(f'In {pfad.name} gibt es keinen <script id="{q["skript"]}">')
        daten = json.loads(treffer.group(1))
    else:
        daten = json.loads(text)

    # Bei Bedarf die eigentliche Liste aus dem Objekt herausnehmen
    if q.get("liste"):
        daten = daten[q["liste"]]
    return daten


def punkte_lesen(q: dict):
    """Gibt die Koordinaten einer Quelle als Liste von (lon, lat) zurück."""
    feld_lat = q.get("lat", "lat")
    feld_lon = q.get("lon", "lon")
    ohne = q.get("ohne", {})
    punkte = []
    for z in zeilen_aus_quelle(q):
        # Zeilen überspringen, die laut "ohne" nicht in die Fläche sollen
        if any(str(z.get(k)) == str(v) for k, v in ohne.items()):
            continue
        lat, lon = zahl(z.get(feld_lat)), zahl(z.get(feld_lon))
        if lat is None or lon is None:
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            print(f"  ! Koordinate außerhalb des gültigen Bereichs übersprungen: {lat}, {lon}")
            continue
        punkte.append((lon, lat))
    return punkte


# --------------------------------------------------------------------------- #
# Umriss berechnen
# --------------------------------------------------------------------------- #
def umriss(punkte, radius_km, schliessen_km, vereinfachen_km):
    """
    Berechnet aus Punkten (lon, lat) die abgedeckte Fläche.

    Damit Kreise wirklich rund werden und Abstände in km stimmen, wird
    vorübergehend in ein einfaches ebenes Koordinatensystem um die Mitte
    der Punkte umgerechnet (Längengrade mit dem Kosinus der Breite
    gestaucht). Für Gebiete von einigen hundert Kilometern ist das völlig
    ausreichend genau.
    """
    lon0 = sum(p[0] for p in punkte) / len(punkte)
    lat0 = sum(p[1] for p in punkte) / len(punkte)
    kx = KM_JE_GRAD * math.cos(math.radians(lat0))  # km je Längengrad an dieser Breite
    ky = KM_JE_GRAD                                  # km je Breitengrad

    hin = lambda lon, lat: ((lon - lon0) * kx, (lat - lat0) * ky)
    zurueck = lambda x, y: (round(lon0 + x / kx, 3), round(lat0 + y / ky, 3))

    eben = MultiPoint([hin(*p) for p in punkte])

    # Kreise um alle Punkte, vereinigt
    flaeche = eben.buffer(radius_km, quad_segs=8)
    # Lücken schließen: aufblähen und um denselben Betrag wieder schrumpfen
    flaeche = flaeche.buffer(schliessen_km, quad_segs=8).buffer(-schliessen_km, quad_segs=8)
    flaeche = unary_union(flaeche).simplify(vereinfachen_km, preserve_topology=True)

    # Kleine Löcher (z. B. punktfreie Täler) füllen – für eine Übersicht stören sie nur
    polys = list(flaeche.geoms) if isinstance(flaeche, MultiPolygon) else [flaeche]
    gefuellt = []
    for p in polys:
        loecher = [r for r in p.interiors if Polygon(r).area > 400]  # nur Löcher > 400 km² behalten
        gefuellt.append(Polygon(p.exterior, loecher))

    # Zurück in Länge/Breite. Die Kartenbibliothek d3 erwartet den Außenring im
    # Uhrzeigersinn (orient mit sign=-1), sonst würde sie die Fläche als
    # „ganze Erde außer diesem Gebiet“ deuten.
    ergebnis = []
    for p in gefuellt:
        aussen = [zurueck(x, y) for x, y in p.exterior.coords]
        innen = [[zurueck(x, y) for x, y in r.coords] for r in p.interiors]
        ergebnis.append(orient(Polygon(aussen, innen), sign=-1.0))

    geom = MultiPolygon(ergebnis)
    flaeche_km2 = sum(p.area for p in gefuellt)
    return mapping(geom), (round(lon0, 3), round(lat0, 3)), flaeche_km2


# --------------------------------------------------------------------------- #
# Hauptprogramm
# --------------------------------------------------------------------------- #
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


def main():
    register = json.loads(REGISTER.read_text(encoding="utf-8"))
    karten_aus = []

    for karte in register["karten"]:
        print(f"Karte {karte['name']}:")
        param = {k: karte.get(k, v) for k, v in STANDARD.items()}
        alle_punkte = []
        fuehrer_aus = []

        for f in karte["fuehrer"]:
            pts = punkte_lesen(f["punkte"])
            print(f"  {f.get('kurz', f['id'])}: {len(pts)} Lokalitäten")
            alle_punkte += pts
            # Für die Seite alles außer der Punktquelle übernehmen, dazu die Anzahl
            eintrag = {k: v for k, v in f.items() if k != "punkte"}
            eintrag["n"] = len(pts)
            fuehrer_aus.append(eintrag)

        if not alle_punkte:
            print("  ! keine Koordinaten gefunden – Karte wird übersprungen")
            continue

        gebiet, zentrum, km2 = umriss(alle_punkte, **param)
        km2_text = f"{km2:,.0f}".replace(",", ".")  # deutsche Tausenderpunkte
        print(f"  Umriss: {len(gebiet['coordinates'])} Teilfläche(n), rund {km2_text} km²")

        eintrag = {k: v for k, v in karte.items() if k not in ("fuehrer", *STANDARD)}
        eintrag.update({"fuehrer": fuehrer_aus, "zentrum": zentrum, "gebiet": gebiet})
        karten_aus.append(eintrag)

    # Bilder und Wahrzeichen prüfen: Fehlt eine Datei, wird sie weggelassen, statt dass die Seite ein Loch zeigt
    for k in karten_aus:
        if k.get("wahrzeichen") and not (ORDNER / k["wahrzeichen"]).exists():
            print(f"  ! Wahrzeichen fehlt: {k.pop('wahrzeichen')}")
        if k.get("bild") and not (ORDNER / k["bild"]["datei"]).exists():
            print(f"  ! Bild fehlt: {k.pop('bild')['datei']}")

    daten = {"stand": date.today().isoformat(), "ansicht": register.get("ansicht", {}),
             "grundkarte": register["grundkarte"], "karten": karten_aus}
    # Als Skript (window.FUEHRER = …) statt reinem JSON, damit die Seite auch
    # direkt von der Festplatte (file://) geöffnet funktioniert
    AUSGABE.write_text(
        "// Automatisch erzeugt von gebiete.py aus fuehrer.json – nicht von Hand bearbeiten.\n"
        "window.FUEHRER = " + json.dumps(daten, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    print(f"Geschrieben: {AUSGABE.name} ({AUSGABE.stat().st_size / 1024:.1f} KB)")

    # Zum Schluss prüfen, ob jede Karte auf der Europakarte oder einer Nebenkarte liegt
    for k in verteilen(karten_aus, register["grundkarte"])[2]:
        print(f"  ! {k['name']} liegt außerhalb der Karte und steht nur in der Liste (Nebenkarte anlegen)")


if __name__ == "__main__":
    main()
