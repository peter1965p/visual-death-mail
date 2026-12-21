"""Signaturen pro Konto: Text einsetzen und beim Wechsel des Absenders austauschen. Reiner Text, abgetrennt mit „-- “ (RFC 3676)."""
TRENNER = "-- "
MAX_LAENGE = 2000


def sauber(text: str) -> str:
    """Eingabe aus dem Dialog: Zeilenenden vereinheitlichen, Leerzeichen am Zeilenende und Leerzeilen am Rand weg, begrenzen."""
    zeilen = [z.rstrip() for z in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join(zeilen).strip("\n")[:MAX_LAENGE]


def block(signatur: str) -> str:
    """Der Text, der in die Mail kommt (leer, wenn das Konto keine Signatur hat)."""
    s = sauber(signatur)
    return f"\n\n{TRENNER}\n{s}" if s else ""


def einsetzen(text: str, signatur: str) -> str:
    """Signatur oben, vor Zitat oder weitergeleiteter Mail: dort steht der Cursor und dort schreibt man. Entwürfe beginnen mit Leerzeilen."""
    return block(signatur) + text


def tauschen(text: str, alt: str, neu: str) -> tuple[str, bool]:
    """Ersetzt die (unveränderte) Signatur des bisherigen Absenders durch die des neuen. Wurde sie von Hand bearbeitet oder gelöscht,
    bleibt der Text, wie er ist; Rückgabe: (Text, ersetzt?)."""
    a, n = block(alt), block(neu)
    if a and a in text:
        return text.replace(a, n, 1), True
    return text, False


# ---------------------------------------------------------------------------------------------------------------------------------------
# HTML-Signaturen (Tabellen, Farben, Links, Logo). Der Quelltext wird beim Speichern bereinigt und bleibt sonst so, wie er ist.
import base64
import binascii
import re
from html import escape
from html.parser import HTMLParser

from . import bilder

MAX_HTML = 300_000          # Zeichen insgesamt (ein kleines Logo als Base64 passt locker hinein)
MAX_BILD_BYTES = 200_000    # je eingebettetem Bild
MAX_BILDER = 6
SIG_STIL = bilder.STIL_ERLAUBT | {"display", "border-collapse", "border-spacing", "border-radius", "text-transform", "max-width"}
DATEN_BILD = re.compile(r"^data:image/(png|jpe?g|gif);base64,([A-Za-z0-9+/=\s]+)$", re.I)
LINK_OK = ("http://", "https://", "mailto:", "tel:")


class _Sauber(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.aus: list[str] = []
        self.skip = 0
        self.bilder = 0

    def handle_starttag(self, tag, attrs):
        if tag in bilder.WEG_MIT_INHALT:
            self.skip += 1
            return
        if self.skip or tag not in bilder.ERLAUBT:
            return
        a = {k: v for k, v in attrs if v is not None}
        teile = []
        if tag == "img":
            q = (a.get("src") or "").strip()
            m = DATEN_BILD.match(q)
            if m:
                try:
                    roh = base64.b64decode(re.sub(r"\s", "", m.group(2)), validate=True)
                except (binascii.Error, ValueError):
                    return
                if len(roh) > MAX_BILD_BYTES or self.bilder >= MAX_BILDER:
                    return
                self.bilder += 1
                teile.append(f'src="{escape(q, quote=True)}"')
            elif q.lower().startswith("https://"):
                teile.append(f'src="{escape(q, quote=True)}"')   # Logo auf der eigenen Webseite: der Empfänger lädt es selbst
            else:
                return
        for k, v in attrs:
            if v is None or k == "src" or k not in bilder.ATTRIBUTE:
                continue
            if k == "href" and not v.strip().lower().startswith(LINK_OK):
                continue
            teile.append(f'{k}="{escape(v, quote=True)}"')
        stil, _versteckt = bilder.stil_filtern(a.get("style", ""), SIG_STIL)
        if stil and tag != "br":
            teile.append(f'style="{escape(stil, quote=True)}"')
        self.aus.append(f"<{tag}{' ' if teile else ''}{' '.join(teile)}>")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in bilder.WEG_MIT_INHALT:
            self.skip = max(0, self.skip - 1)
        elif not self.skip and tag in bilder.ERLAUBT and tag not in bilder.LEER:
            self.aus.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.aus.append(escape(data, quote=False))


def html_sauber(html: str) -> str:
    """Skripte, Formulare, fremde Adressen und gefährliche Stile fallen weg. Bilder bleiben nur als Base64-Daten (png, jpeg, gif) oder https-Adresse."""
    if not (html or "").strip():
        return ""
    p = _Sauber()
    try:
        p.feed(html[:MAX_HTML * 2])
        p.close()
    except Exception:  # noqa: BLE001 – kaputtes HTML darf nie das Speichern kippen
        return ""
    return "".join(p.aus).strip()[:MAX_HTML]


def bilder_einbetten(html: str) -> tuple[str, list[tuple[str, bytes, str]]]:
    """Macht aus Base64-Bildern Anhänge im Text („cid:“), denn viele Mailprogramme blenden Bilder aus Daten-Adressen aus.
    Rückgabe: (HTML mit cid-Verweisen, [(cid, Bytes, png|jpeg|gif)])."""
    gefunden: list[tuple[str, bytes, str]] = []

    def tausch(m):
        d = DATEN_BILD.match(m.group(2).strip())
        if not d:
            return m.group(0)
        try:
            roh = base64.b64decode(re.sub(r"\s", "", d.group(2)), validate=True)
        except (binascii.Error, ValueError):
            return m.group(0)
        cid = f"sig{len(gefunden) + 1}.{abs(hash(roh)) % 10**8:08d}@vdmail"
        gefunden.append((cid, roh, "jpeg" if d.group(1).lower().startswith("jp") else d.group(1).lower()))
        return f'{m.group(1)}cid:{cid}"'
    return re.sub(r'(<img\b[^>]*?\bsrc=")([^"]+)"', tausch, html), gefunden


def vorschau(html: str) -> tuple[str, dict[str, bytes]]:
    """Für die Anzeige im Programm: Bilder als benannte Ressourcen (`vdsig:N`), fremde Adressen werden nicht geladen."""
    res: dict[str, bytes] = {}

    def tausch(m):
        d = DATEN_BILD.match(m.group(2).strip())
        if not d:
            return f'{m.group(1)}vdsig:fehlt"'
        try:
            roh = base64.b64decode(re.sub(r"\s", "", d.group(2)), validate=True)
        except (binascii.Error, ValueError):
            return f'{m.group(1)}vdsig:fehlt"'
        name = f"vdsig:{len(res)}"
        res[name] = roh
        return f'{m.group(1)}{name}"'
    return re.sub(r'(<img\b[^>]*?\bsrc=")([^"]+)"', tausch, html), res


def als_text(html: str) -> str:
    """Die Textfassung für Mails mit HTML-Signatur (Textteil der Mail) – Links als „Text (Adresse)“."""
    from . import mailleser
    text, _ = mailleser.html_zu_text(html)
    return sauber(mailleser.klartext(text))


_ANREDE = re.compile(r"^.{3,200}\b(schrieb|wrote)\b.*:\s*$", re.I)
_URL = re.compile(r"(https?://[^\s<>\"']+?)(?=[.,;:!?)]*(?:\s|$))")


def _absatz(zeilen: list[str]) -> str:
    t = escape("\n".join(zeilen), quote=False)
    t = _URL.sub(lambda m: f'<a href="{m.group(1)}">{m.group(1)}</a>', t)
    return t.replace("\n", "<br>\n")


def nachricht_html(text: str, sig_html: str, schrift: str = "Arial, Helvetica, sans-serif") -> str:
    """HTML-Fassung einer geschriebenen Mail: eigener Text, darunter die Signatur, darunter das Zitat (wie bei Thunderbird mit Antwort oben)."""
    zeilen = (text or "").replace("\r\n", "\n").split("\n")
    schnitt = next((i for i, z in enumerate(zeilen) if _ANREDE.match(z.strip()) and i + 1 < len(zeilen) and zeilen[i + 1].lstrip().startswith(">")), None)
    oben, unten = (zeilen[:schnitt], zeilen[schnitt:]) if schnitt is not None else (zeilen, [])
    teile = []
    if "\n".join(oben).strip():
        teile.append(f"<div>{_absatz(oben).strip()}</div>")
    if sig_html.strip():
        teile.append(f'<div style="margin-top:14px">{sig_html}</div>')
    if unten:
        kopf = unten[0]
        zitat = [z.lstrip()[1:].lstrip() if z.lstrip().startswith(">") else z for z in unten[1:]]
        teile.append(f'<div style="margin-top:14px">{escape(kopf)}<blockquote style="margin:6px 0 0 0;padding-left:10px;border-left:2px solid #bbbbbb;color:#555555">'
                     f"{_absatz(zitat)}</blockquote></div>")
    return f'<div style="font-family:{schrift};font-size:14px">' + "".join(teile) + "</div>"
