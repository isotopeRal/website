# Design „Schichten“

Gemeinsames Aussehen der Website. Jede Seite bindet `ansicht.js` und `schichten.css` ein, die einzelnen Führer zusätzlich `fuehrer.css`.

| Ordner/Datei | Inhalt |
|---|---|
| `schichten.css` | Farben, Schriften, Schichten, Kopfzeile, Abschnitte, Knöpfe. Farben und Maße stehen ganz oben unter `:root`. |
| `fuehrer.css` | Aussehen der einzelnen geologischen Führer (`geotope/*/index.html`), für beide Ansichten |
| `ansicht.js` | Umschalter Tagschicht/Nachtschicht |
| `muster/` | Signaturen der Schichten (SVG-Kacheln) |
| `schrift/` | D-DIN und Fira Sans samt Lizenzen (SIL Open Font License) |
| `bilder/` | Bilder der Startseite (WebP) |
| `teile/` | gemeinsame Kopf- und Fußzeile aller Seiten |

## Tagschicht und Nachtschicht

Die Website hat eine helle und eine dunkle Ansicht. `ansicht.js` setzt am `<html>` das Merkmal `data-schicht="tag"` oder `"nacht"` und ergänzt den Knopf in der Kopfzeile. Ohne eigene Wahl gilt die Einstellung des Geräts.

- Die Farben der Nachtschicht stehen in `schichten.css` unter `:root[data-schicht="nacht"]`. In neuen Regeln immer die Farbnamen verwenden (`var(--tinte)`, `var(--schild)` …), dann passt die dunkle Ansicht von selbst.
- `muster/nacht/` enthält die Signaturen in den dunkleren Farben, `geotope/uebersicht/karte/nacht/` und `wahrzeichen/nacht/` die dunklen Karten und Zeichnungen (gleiche Dateinamen).
- Bilder nur für eine Ansicht bekommen die Klasse `nur-tag` oder `nur-nacht`.

## Kopf- und Fußzeile

Sie stehen nur einmal in `teile/kopf.html` und `teile/fuss.html`. In den Seiten steht dafür eine Zeile wie `<!-- KOPF:boden -->` und `<!-- FUSS:boden -->`; `optimize/teile.py` setzt sie beim Veröffentlichen ein. Das Wort hinter dem Doppelpunkt (`boden`, `sand`, `floez`, `granit`) bestimmt die Farbe und den markierten Menüpunkt. Die Startseite hat eine eigene Kopfzeile.

Eine Seite direkt von der Festplatte geöffnet zeigt deshalb noch kein Menü. Vorschau: `python3 optimize/build.py . _site`, dann `_site/index.html` öffnen.

## Neuer geologischer Führer

Am einfachsten einen bestehenden Führer kopieren. Wichtig sind vier Stellen in seiner `index.html`:

1. im `<head>` vor den eigenen Stilen: `<script src="../../design/ansicht.js"></script>` und `<link rel="stylesheet" href="../../design/schichten.css">`
2. nach den eigenen Stilen: `<link rel="stylesheet" href="../../design/fuehrer.css">`
3. direkt vor `<div class="app">`: `<!-- KOPF:sand -->` und `<div class="sand band-kopf"></div>`
4. liegt das Gebiet an der Küste, am `<html>` das Merkmal `data-kueste` (dann ist der Grund ohne Hintergrundkarte Meer statt Land)

Art- und Kapitelfarben (`--c-…`, `--r1` …) stehen weiter im Führer selbst, für die Nachtschicht unter `:root[data-theme="dark"]`.

## MinGuru

Die App [MinGuru](https://github.com/isotopeRal/MinGuru) liegt in einem eigenen Repo, lädt aber `ansicht.js`, `schichten.css`, Schriften, Muster und Logos von hier. Änderungen an Farben und Schriften wirken deshalb auch dort. Diese Dateien bitte nicht umbenennen. Die Kopfzeile steht in MinGuru noch einmal (`quellen/template.html`); bei einem neuen Menüpunkt dort nachziehen.

## KartGuru

Die Rennauswertung [KartGuru](https://github.com/isotopeRal/KartGuru) liegt ebenfalls in einem eigenen Repo und lädt das Design wie MinGuru von hier. Der Helm in der Kopfzeile führt dorthin. Auch in KartGuru steht die Kopfzeile noch einmal (`index.html`); bei einem neuen Menüpunkt dort nachziehen.

## Nicepage

Die Website braucht Nicepage nicht mehr. Bitte keinen Nicepage-Export mehr hochladen, er würde die neuen Seiten überschreiben.
