# Design „Schichten“

Gemeinsames Aussehen der Website. `schichten.css` ist die einzige Stilvorlage, jede Seite bindet nur sie ein. Sie braucht weder Nicepage noch JavaScript.

| Ordner/Datei | Inhalt |
|---|---|
| `schichten.css` | Farben, Schriften, Schichten, Kopfzeile, Abschnitte, Knöpfe. Farben und Maße stehen ganz oben unter `:root`. |
| `muster/` | Signaturen der Schichten (SVG-Kacheln) |
| `schrift/` | D-DIN und Fira Sans samt Lizenzen (SIL Open Font License) |
| `bilder/` | Bilder der Startseite (WebP) |
| `teile/` | gemeinsame Kopf- und Fußzeile aller Seiten |

## Kopf- und Fußzeile

Sie stehen nur einmal in `teile/kopf.html` und `teile/fuss.html`. In den Seiten steht dafür eine Zeile wie `<!-- KOPF:boden -->` und `<!-- FUSS:boden -->`; `optimize/teile.py` setzt sie beim Veröffentlichen ein. Das Wort hinter dem Doppelpunkt (`boden`, `sand`, `floez`, `granit`) bestimmt die Farbe und den markierten Menüpunkt. Die Startseite hat eine eigene Kopfzeile.

Eine Seite direkt von der Festplatte geöffnet zeigt deshalb noch kein Menü. Vorschau: `python3 optimize/build.py . _site`, dann `_site/index.html` öffnen.

## Nicepage

Die Website braucht Nicepage nicht mehr. Bitte keinen Nicepage-Export mehr hochladen, er würde die neuen Seiten überschreiben.
