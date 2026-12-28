"""
Erzeugt aus den Textdateien in lunedi/beitraege/ die Seiten der Reihe Lignite-Lunedi:

  * eine Seite je Beitrag         blog/lignite-lunedi-NN.html
  * die Übersicht nach Themen     LigniteLunedi.html
  * die drei neuesten Beiträge    index.html, zwischen LUNEDI:ANFANG und LUNEDI:ENDE

Wird von build.py aufgerufen. Wie man einen Beitrag schreibt, steht in lunedi/LIESMICH.md.
Benötigt nur Python 3 und Pillow.
"""
import html
import re
import shutil
import sys
import unicodedata
from pathlib import Path

from PIL import Image, ImageOps

from teile import kopf_und_fuss

# ---------- Einstellungen ----------
EMOJIS_ZEIGEN = False      # True: Emojis aus den LinkedIn-Texten auch auf der Website zeigen
HASHTAGS_ZEIGEN = False    # True: #Hashtags zeigen; False: „#Lausitz“ wird im Satz zu „Lausitz“,
                           #       reine Hashtag-Zeilen entfallen
KLEIN = 720                # Breite der Vorschaubilder in Pixel

EMOJI = re.compile(
    "[\U0001F000-\U0001FBFF\u2600-\u27BF\u231A\u231B\u23E9-\u23FA\u2B05-\u2B55\uFE0F\u200D\u20E3]+"
)
# Fette/kursive „Schriften“ aus LinkedIn-Generatoren (𝗙𝗮𝘇𝗶𝘁). ¹³C, CO₂ und Ähnliches gehören nicht dazu.
ZIERSCHRIFT = re.compile("[\U0001D400-\U0001D7FF]+")
NUR_HASHTAGS = re.compile(r"(#[^\W\d]\w*[\s,.]*)+")


# --------------------------------------------------------------------------- #
# Einlesen
# --------------------------------------------------------------------------- #
def normale_schrift(t: str) -> str:
    """𝗙𝗮𝘇𝗶𝘁 → Fazit: Zierbuchstaben werden normale Buchstaben, auch mit Umlautpunkten."""
    t = ZIERSCHRIFT.sub(lambda m: unicodedata.normalize("NFKC", m.group(0)), t)
    return unicodedata.normalize("NFC", t)


class Beitrag:
    """Ein Beitrag: Kopfzeilen („titel: …“) und der Text darunter."""

    PFLICHT = ("titel", "thema")

    def __init__(self, datei: Path):
        self.datei = datei
        roh = datei.read_text(encoding="utf-8").replace("\r\n", "\n")
        roh = normale_schrift(roh)
        teile = re.split(r"^---\s*$", roh, maxsplit=1, flags=re.M)
        if len(teile) != 2:
            sys.exit(f"lunedi/beitraege/{datei.name}: Zeile „---“ zwischen Kopf und Text fehlt")
        self.kopf = {}
        for zeile in teile[0].splitlines():
            if zeile.strip():
                name, _, wert = zeile.partition(":")
                self.kopf[name.strip().lower()] = wert.strip()
        fehlt = [f for f in self.PFLICHT if not self.kopf.get(f)]
        if fehlt:
            sys.exit(f"lunedi/beitraege/{datei.name}: Angabe fehlt: {', '.join(fehlt)}")
        # Eine Zwischenüberschrift ist immer nur eine Zeile, auch wenn die Leerzeile davor oder danach fehlt
        self.text = re.sub(r"^(## [^\n]*)$", r"\n\1\n", teile[1], flags=re.M).strip()

        self.nummer = self.kopf.get("nummer", "")
        self.titel = saeubern(self.kopf["titel"])
        self.thema = self.kopf["thema"]
        self.datum = self.kopf.get("datum", "")
        self.bild = self.kopf.get("bild", "")
        self.bildtext = self.kopf.get("bildtext", "")
        self.bildart = self.kopf.get("bildart", "").lower()      # "", "breit" oder "ganz"
        if self.bildart not in ("", "breit", "ganz"):
            print(f"  ! Lignite-Lunedi {datei.name}: bildart „{self.bildart}“ gibt es nicht, nur „breit“ oder „ganz“")
            self.bildart = ""
        self.unterschrift = ""     # Bildunterschrift des Titelbilds, falls im Text angegeben
        self.adresse = self.kopf.get("adresse") or f"lignite-lunedi-{int(self.nummer):02d}"
        # Für die Sortierung zählt die Nummer; „reihenfolge“ nur für Beiträge außer der Reihe
        self.rang = float(self.kopf.get("reihenfolge") or self.nummer)

    @property
    def marke(self) -> str:
        """„#70, 26.10.2026“"""
        teile = ["#" + self.nummer if self.nummer else self.kopf.get("reihe", "Sonderausgabe"), self.datum]
        return ", ".join(t for t in teile if t)


# --------------------------------------------------------------------------- #
# Text → HTML
# --------------------------------------------------------------------------- #
def saeubern(t: str) -> str:
    if not EMOJIS_ZEIGEN:
        t = re.sub("([0-9])\uFE0F?\u20E3", r"\1.", t)            # Ziffern-Emoji → „1.“
        t = EMOJI.sub(" ", t)
        t = re.sub(r" +([.,;:!?])", r"\1", t)
    if not HASHTAGS_ZEIGEN:
        t = re.sub(r"(?<=[.!?])(\s+#[^\W\d]\w*\.?)+\s*$", "", t)     # „… des Tagebaus. #TonAn“
        t = re.sub(r"(?<![\w/&#])#(?=[^\W\d])", "", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()


def zeile(t: str, nummern: dict, selbst: str = "") -> str:
    """Eine Textstelle: **fett**, [Text](Adresse), nackte Adressen und „#55“ als Link."""
    ablage = []

    def merken(stueck: str) -> str:
        ablage.append(stueck)
        return f"\x00{len(ablage) - 1}\x00"

    def link(adresse: str, text: str) -> str:
        return merken(f'<a href="{html.escape(adresse)}">{html.escape(text, quote=False)}</a>')

    def nackt(m):
        adresse = m.group(0).rstrip(".,;:!?")
        kurz = re.sub(r"^https?://(www\.)?", "", adresse)
        if len(kurz) > 40:
            kurz = kurz.split("/")[0]
        return link(adresse, kurz) + m.group(0)[len(adresse):]

    t = re.sub(r"\[([^\]\n]+)\]\((https?://[^)\s]+|[\w./-]+\.html)\)", lambda m: link(m.group(2), m.group(1)), t)
    t = re.sub(r"https?://[^\s<>()\[\]]+", nackt, t)
    t = saeubern(t)
    t = html.escape(t, quote=False)
    t = re.sub(
        r"(?<!\w)#(\d{2,3})\b",
        lambda m: link(nummern[m.group(1)], "#" + m.group(1))
        if m.group(1) in nummern and nummern[m.group(1)] != selbst else m.group(0),
        t,
    )
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t, flags=re.S)
    t = t.replace("\n", "<br>\n")
    return re.sub("\x00(\\d+)\x00", lambda m: ablage[int(m.group(1))], t)


def bild_tag(site: Path, name: str, alt: str, wurzel: str, extra: str = "") -> str:
    """<img> mit Maßen; leer, wenn die Datei in images/ fehlt."""
    p = site / "images" / name
    if not name or not p.exists():
        return ""
    with Image.open(p) as im:
        b, h = ImageOps.exif_transpose(im).size
    return f'<img src="{wurzel}images/{html.escape(name)}" alt="{html.escape(alt)}" width="{b}" height="{h}"{extra}>'


def text_zu_html(b: Beitrag, site: Path, nummern: dict) -> str:
    bloecke = [x.strip() for x in re.split(r"\n\s*\n", b.text) if x.strip()]
    aus, i, erster = [], 0, True
    selbst = b.adresse + ".html"
    z = lambda t: zeile(t, nummern, selbst)
    while i < len(bloecke):
        x = bloecke[i]
        i += 1
        if m := re.fullmatch(r"!\[(.*?)\]\((.+?)\)", x, re.S):                      # Bild
            if m.group(2) == b.bild:                                               # steht schon oben
                if i < len(bloecke) and re.fullmatch(r"\[[^\n]+\]", bloecke[i]):
                    b.unterschrift = f"<figcaption>{z(bloecke[i][1:-1])}</figcaption>"
                    i += 1
                continue
            tag = bild_tag(site, m.group(2), m.group(1), "../", ' loading="lazy"')
            if not tag:
                print(f"  ! Lignite-Lunedi {b.datei.name}: Bild images/{m.group(2)} fehlt")
                continue
            unter = ""
            if i < len(bloecke) and re.fullmatch(r"\[[^\n]+\]", bloecke[i]):        # [Bildunterschrift]
                unter = f"<figcaption>{z(bloecke[i][1:-1])}</figcaption>"
                i += 1
            aus.append(f"<figure>{tag}{unter}</figure>")
            continue
        if m := re.fullmatch(r"@video\s+(\S+)", x):                                # Video nur verlinken
            v = re.search(r"(?:embed/|v=|youtu\.be/|live/)([\w-]{6,})", m.group(1))
            ziel = f"https://www.youtube.com/watch?v={v.group(1)}" if v else m.group(1)
            aus.append(f'<p><a class="knopf" href="{ziel}">Video auf YouTube ansehen</a></p>')
            continue
        if not HASHTAGS_ZEIGEN and NUR_HASHTAGS.fullmatch(x):
            continue
        if x.startswith("## "):
            t = z(x[3:])
            if t:
                aus.append(f'<p class="vorspann">{t}</p>' if erster else f"<h2>{t}</h2>")
        elif re.match(r"(- |\d+\. )", x) and all(re.match(r"(- |\d+\. )", y) for y in x.split("\n")):
            art = "ul" if x.startswith("- ") else "ol"
            punkte = "".join(f"\n  <li>{z(re.sub(r'^(- |[0-9]+[.] )', '', y))}</li>" for y in x.split("\n"))
            aus.append(f"<{art}>{punkte}\n</{art}>")
        elif x.startswith("<"):
            aus.append(x)                                                          # eigenes HTML
        else:
            t = z(x)
            if re.sub(r"<[^>]+>|\W", "", t):
                kurz = erster and len(re.sub(r"<[^>]+>", "", t)) < 170
                aus.append(f'<p class="vorspann">{t}</p>' if kurz else f"<p>{t}</p>")
        erster = False
    return "\n".join(aus)


# --------------------------------------------------------------------------- #
# Seiten
# --------------------------------------------------------------------------- #
def fuellen(vorlage: str, werte: dict) -> str:
    aus = re.sub(r"\{\{(\w+)\}\}", lambda m: str(werte[m.group(1)]), vorlage)
    return aus


def vorschaubild(site: Path, name: str) -> str:
    """Kleines Bild für Listen. Gibt den Pfad ab Website-Ordner zurück, '' wenn die Datei fehlt."""
    p = site / "images" / name
    if not name or not p.exists():
        return ""
    ziel = site / "blog" / "klein" / (p.stem + ".webp")
    if not ziel.exists():
        ziel.parent.mkdir(parents=True, exist_ok=True)
        im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        im.thumbnail((KLEIN, KLEIN * 2), Image.LANCZOS)
        im.save(ziel, "WEBP", quality=78, method=5)
    return ziel.relative_to(site).as_posix()


def liste(beitraege, pfad: str) -> str:
    return "\n".join(
        f'<li><a href="{pfad}{b.adresse}.html"><span>{b.nummer or "+"}</span>{html.escape(b.titel, quote=False)}</a></li>'
        for b in beitraege
    )


def bauen(site: Path) -> None:
    ordner = site / "lunedi"
    if not ordner.exists():
        return
    beitraege = sorted((Beitrag(p) for p in (ordner / "beitraege").glob("*.md")), key=lambda b: -b.rang)
    vorlage = {n: (ordner / "vorlagen" / f"{n}.html").read_text(encoding="utf-8") for n in ("beitrag", "uebersicht")}

    # Themen in der Reihenfolge der Datei themen.txt:  Thema | Bild | Bildbeschreibung
    themen = []
    for z in (ordner / "themen.txt").read_text(encoding="utf-8").splitlines():
        if z.strip() and not z.startswith("#"):
            themen.append([t.strip() for t in (z + "||").split("|")[:3]])
    bekannt = {t[0] for t in themen}
    for b in beitraege:
        if b.thema not in bekannt:
            sys.exit(f"lunedi/beitraege/{b.datei.name}: Thema „{b.thema}“ steht nicht in lunedi/themen.txt")
    doppelt = {b.adresse for b in beitraege if sum(c.adresse == b.adresse for c in beitraege) > 1}
    if doppelt:
        sys.exit("lunedi/beitraege: gleiche Adresse mehrfach vergeben: " + ", ".join(sorted(doppelt)))

    nummern = {}
    for b in beitraege:
        nummern.setdefault(b.nummer, b.adresse + ".html")

    # --- Beiträge ---
    blog = site / "blog"
    blog.mkdir(exist_ok=True)
    for i, b in enumerate(beitraege):
        werte = kopf_und_fuss(site, "../", "floez")
        inhalt = text_zu_html(b, site, nummern)
        erster = re.search(r"<p[^>]*>(.*?)</p>", inhalt, re.S)
        kurz = html.unescape(re.sub(r"<[^>]+>", "", erster.group(1))) if erster else b.titel
        gross = bild_tag(site, b.bild, b.bildtext, "../")
        if b.bild and not gross:
            print(f"  ! Lignite-Lunedi {b.datei.name}: Bild images/{b.bild} fehlt")
        neuer = beitraege[i - 1] if i else None
        aelter = beitraege[i + 1] if i + 1 < len(beitraege) else None
        blaettern = ""
        if aelter:
            blaettern += f'<a href="{aelter.adresse}.html"><span>Davor</span>{html.escape(aelter.titel, quote=False)}</a>'
        if neuer:
            blaettern += f'<a class="rechts" href="{neuer.adresse}.html"><span>Danach</span>{html.escape(neuer.titel, quote=False)}</a>'
        mehr = [c for c in beitraege if c.thema == b.thema and c is not b][:6]
        werte.update(
            titel=html.escape(b.titel, quote=False),
            titel_attr=html.escape(b.titel),
            kurz=html.escape(re.sub(r"\s+", " ", kurz)[:200]),
            marke=b.marke,
            bild_breit={
                "breit": f'<div class="panorama">{gross}</div>',
                "ganz": f'<div class="abschnitt"><div class="floez"></div>'
                        f'<figure class="inhalt ganzbild">{gross}{b.unterschrift}</figure></div>',
            }.get(b.bildart, "") if gross else "",
            bild=f"<figure>{gross}{b.unterschrift}</figure>" if gross and not b.bildart else "",
            og_bild=f'<meta property="og:image" content="https://isotoperal.github.io/website/images/{b.bild}">' if gross else "",
            text=inhalt,
            thema=b.thema,
            mehr=f'<aside>\n<h2>{b.thema}</h2>\n<ul class="titelliste">\n{liste(mehr, "")}\n</ul>\n</aside>' if mehr else "",
            blaettern=blaettern,
        )
        (blog / f"{b.adresse}.html").write_text(fuellen(vorlage["beitrag"], werte), encoding="utf-8")

    # --- Übersicht ---
    abschnitte = []
    for name, bild, alt in themen:
        darin = [b for b in beitraege if b.thema == name]
        if not darin:
            continue
        klein = vorschaubild(site, bild)
        img = f'<img src="{klein}" alt="{html.escape(alt)}" loading="lazy">' if klein else ""
        abschnitte.append(
            f'<section class="thema">\n{img}\n<div>\n<h2>{name}</h2>\n'
            f'<ul class="titelliste">\n{liste(darin, "blog/")}\n</ul>\n</div>\n</section>'
        )
    n = beitraege[0]
    werte = kopf_und_fuss(site, "./", "floez")
    # Anreißer: erster Absatz; ist er sehr kurz, kommt der zweite dazu
    saetze = [re.sub(r"<[^>]+>", "", x) for x in re.findall(r"<p[^>]*>(?!<a class)(.*?)</p>", text_zu_html(n, site, nummern), re.S)]
    anreisser = saetze[0] if saetze else ""
    if len(saetze) > 1 and len(anreisser) < 80:
        anreisser = re.sub(r"(?<=\w)$", ".", anreisser) + " " + saetze[1]
    werte.update(
        neu_adresse=f"blog/{n.adresse}.html",
        neu_bild=bild_tag(site, n.bild, n.bildtext, ""),
        neu_marke=n.marke,
        neu_titel=html.escape(n.titel, quote=False),
        neu_text=anreisser,
        anzahl=len(beitraege),
        themen="\n\n".join(abschnitte),
    )
    (site / "LigniteLunedi.html").write_text(fuellen(vorlage["uebersicht"], werte), encoding="utf-8")

    # --- die drei neuesten auf der Startseite ---
    karten = []
    for b in [b for b in beitraege if vorschaubild(site, b.bild)][:3]:
        karten.append(
            f'<a href="blog/{b.adresse}.html">\n'
            f'  <img src="{vorschaubild(site, b.bild)}" alt="{html.escape(b.bildtext)}" loading="lazy">\n'
            f"  <span>{b.marke}</span>\n  <h3>{html.escape(b.titel, quote=False)}</h3>\n</a>"
        )
    start = site / "index.html"
    s = start.read_text(encoding="utf-8")
    neu, treffer = re.subn(
        r"(<!-- LUNEDI:ANFANG.*?-->).*?(<!-- LUNEDI:ENDE -->)",
        lambda m: m.group(1) + "\n" + "\n".join(karten) + "\n" + m.group(2), s, flags=re.S,
    )
    if treffer:
        start.write_text(neu, encoding="utf-8")
    else:
        print("  ! index.html enthält keine LUNEDI-Marken, die neuesten Beiträge wurden nicht eingesetzt")

    # --- alte Blog-Übersicht leitet auf die neue Seite um ---
    (blog / "blog.html").write_text(
        '<!DOCTYPE html>\n<html lang="de"><head><meta charset="utf-8"><title>Lignite-Lunedi</title>'
        '<link rel="canonical" href="../LigniteLunedi.html"><meta http-equiv="refresh" content="0;url=../LigniteLunedi.html">'
        '</head><body><a href="../LigniteLunedi.html">Weiter zu Lignite-Lunedi</a></body></html>\n',
        encoding="utf-8",
    )

    shutil.rmtree(ordner)                          # Textquellen und Vorlagen nicht veröffentlichen
    print(f"Lignite-Lunedi: {len(beitraege)} Beiträge, {len(abschnitte)} Themen")
