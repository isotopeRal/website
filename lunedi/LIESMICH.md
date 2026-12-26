# Lignite-Lunedi

Jeder Beitrag ist eine Textdatei in `beitraege/`. Beim Veröffentlichen entstehen daraus automatisch die Beitragsseite, die Übersicht `LigniteLunedi.html` und die drei neuesten auf der Startseite. HTML oder Nicepage braucht es dafür nicht.

## Neuer Beitrag in drei Schritten

1. Bild in den Ordner `images/` legen.
2. In `lunedi/beitraege/` eine Datei `71.md` anlegen (geht direkt auf GitHub: „Add file“).
3. Kopf ausfüllen und den LinkedIn-Text darunter einfügen:

```
nummer: 71
datum: 02.11.2026
titel: Titel des Beitrags
thema: Entwässerung und Grundwasser
bild: LN71.jpeg
bildtext: Was auf dem Bild zu sehen ist
---
Erster Absatz.

## Zwischenüberschrift

Nächster Absatz mit **fetten Wörtern** und einem [Link](https://www.beispiel.de).

- Aufzählung
- noch ein Punkt

![Bildbeschreibung](LN71-2.jpeg)

[Bildunterschrift in eckigen Klammern]
```

Absätze trennt eine Leerzeile. Vor und nach einer Zwischenüberschrift darf sie fehlen.

## Gut zu wissen

- **Emojis und Hashtags** dürfen im Text bleiben. Die Website blendet sie aus: aus „#Lausitz“ wird im Satz „Lausitz“, reine Hashtag-Zeilen entfallen. Umschalten lässt sich das oben in `optimize/lunedi.py`.
- **Fettschrift aus LinkedIn-Generatoren** (𝗙𝗮𝘇𝗶𝘁) wird automatisch zu normaler Schrift. Überschriften sind auf der Website von allein fett.
- **„#55“** im Text wird automatisch zum Link auf Beitrag 55.
- **`thema`** muss genau so in `themen.txt` stehen. Dort legst du auch neue Themen, ihre Reihenfolge und ihr Bild fest.
- **`bildart`** legt fest, wie das Titelbild auf der Beitragsseite erscheint:
  - ohne Angabe: vollständig, in der Textspalte
  - `bildart: ganz`: vollständig und größer, über dem Text. Gut für Infografiken, Comics und Hochformat.
  - `bildart: breit`: als flacher Streifen über die ganze Breite, **oben und unten beschnitten**. Nur für Landschaftsfotos im Querformat.
- **`adresse`** ist nur nötig, wenn die Seite anders heißen soll als `blog/lignite-lunedi-71.html`.
- **Fehlt ein Bild**, erscheint der Beitrag ohne Bild, und das Protokoll unter „Actions“ nennt den Dateinamen.

Vorschau am eigenen Rechner: `python3 optimize/build.py . _site`, danach `_site/LigniteLunedi.html` öffnen.
