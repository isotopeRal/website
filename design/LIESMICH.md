# Design „Schichten“

Gemeinsames Aussehen der Website. `schichten.css` ist die einzige Stilvorlage, jede Seite bindet nur sie ein. Sie braucht weder Nicepage noch JavaScript.

| Ordner/Datei | Inhalt |
|---|---|
| `schichten.css` | Farben, Schriften, Schichten, Kopfzeile, Abschnitte, Knöpfe. Farben und Maße stehen ganz oben unter `:root`. |
| `muster/` | Signaturen der Schichten (SVG-Kacheln) |
| `schrift/` | D-DIN und Fira Sans samt Lizenzen (SIL Open Font License) |
| `bilder/` | Bilder der Startseite (WebP) |

## Neuer Lignite-Lunedi auf der Startseite

In `index.html` nach „Die drei neuesten Beiträge“ suchen. Den obersten `<a>`-Block kopieren, Link, Bild, Nummer, Datum und Titel anpassen, den untersten Block löschen.

## Achtung beim Nicepage-Export

Nicepage schreibt beim Export eine eigene `index.html`. Diese Datei nach einem Export nicht mit hochladen, sonst ist die alte Startseite wieder da.
