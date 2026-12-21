"""Mails mit Bildern ansehen: nur auf ausdrücklichen Wunsch (oder bei vertrauten Absendern).
Das HTML wird bereinigt (keine Skripte, Formulare, Rahmen, fremde Stile), Bilder kommen aus der Mail selbst (cid:) oder werden
einmalig heruntergeladen. Winzige Tracking-Pixel bleiben auch dann blockiert."""
import email
import email.policy
import ipaddress
import socket
import urllib.request
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlparse

ERLAUBT = {"p", "div", "span", "br", "b", "strong", "i", "em", "u", "a", "table", "tr", "td", "th", "tbody", "thead", "ul", "ol", "li",
           "h1", "h2", "h3", "h4", "h5", "h6", "img", "hr", "blockquote", "font", "center", "small", "big", "sub", "sup", "pre", "tfoot"}
WEG_MIT_INHALT = {"script", "style", "head", "title", "iframe", "object", "embed", "form", "noscript", "svg", "video", "audio", "template"}
ATTRIBUTE = {"href", "alt", "width", "height", "bgcolor", "align", "valign", "colspan", "rowspan", "cellpadding", "cellspacing", "border",
             "color", "face", "size"}
# Was Qt aus CSS versteht und harmlos ist; alles andere (Positionierung, url(), Animationen …) fällt weg.
STIL_ERLAUBT = {"color", "background-color", "background", "font-size", "font-weight", "font-style", "font-family", "text-align", "line-height",
                "padding", "padding-top", "padding-bottom", "padding-left", "padding-right", "margin", "margin-top", "margin-bottom",
                "margin-left", "margin-right", "width", "height", "text-decoration", "border", "border-top", "border-bottom", "border-left",
                "border-right", "border-color", "border-width", "border-style", "vertical-align", "white-space", "letter-spacing"}
LEER = {"br", "img", "hr", "input", "meta", "link", "area", "col", "base", "wbr", "source", "track", "param"}
MAX_BILD = 4_000_000


def stil_filtern(stil: str, erlaubt=None) -> tuple[str, bool]:
    """Behält nur harmlose Anweisungen; zweiter Wert: das Element ist unsichtbar (Vorschautext, Platzhalter)."""
    keep, versteckt = [], False
    for teil in (stil or "").split(";"):
        if ":" not in teil:
            continue
        k, _, v = teil.partition(":")
        k, v = k.strip().lower(), v.strip().replace("!important", "").strip()
        vl = v.lower().replace(" ", "")
        if (k == "display" and vl == "none") or (k == "visibility" and vl == "hidden") or k == "mso-hide" or (k in ("max-height", "max-width", "height", "width") and vl in ("0", "0px")):
            versteckt = True
        if (k == "font-size" and vl in ("0", "0px")) or (k == "opacity" and vl == "0"):
            versteckt = True
        if k in (erlaubt or STIL_ERLAUBT) and "url(" not in vl and "expression" not in vl and "javascript" not in vl:
            keep.append(f"{k}:{v}")
    return ";".join(keep), versteckt
MAX_BILDER = 40


def _winzig(a: dict) -> bool:
    stil = (a.get("style") or "").replace(" ", "").lower()
    return (a.get("width") in ("1", "0", "1px") or a.get("height") in ("1", "0", "1px")
            or "width:1px" in stil or "height:1px" in stil or "display:none" in stil)


class Bereiniger(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.aus: list[str] = []
        self.quellen: list[str] = []  # Index = Nummer des Bildes
        self.tracker = 0
        self._skip = 0
        self._stapel: list[tuple[str, bool]] = []  # offene Elemente; True = hat das Verstecken eingeschaltet

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in WEG_MIT_INHALT:
            self._skip += 1
            self._stapel.append((tag, True))
            return
        stil, versteckt = stil_filtern(a.get("style", ""))
        if tag not in LEER:
            self._stapel.append((tag, versteckt))
            if versteckt:
                self._skip += 1
        if self._skip or tag not in ERLAUBT:
            return
        if tag == "img":
            q = (a.get("src") or "").strip()
            if _winzig(a):
                self.tracker += 1
                return
            if len(self.quellen) >= MAX_BILDER or not q.lower().startswith(("http://", "https://", "cid:")):
                return
            self.quellen.append(q)
            breite = a.get("width") if (a.get("width") or "").isdigit() else None
            self.aus.append(f'<img src="vdbild:{len(self.quellen) - 1}"' + (f' width="{breite}"' if breite else "")
                            + f' alt="{escape(a.get("alt") or "", quote=True)}">')
            return
        teile = []
        for k, v in attrs:
            if k not in ATTRIBUTE or v is None:
                continue
            if k == "href" and not v.strip().lower().startswith(("http://", "https://", "mailto:")):
                continue
            teile.append(f'{k}="{escape(v, quote=True)}"')
        if stil and tag != "br":
            teile.append(f'style="{escape(stil, quote=True)}"')
        self.aus.append(f"<{tag}{' ' if teile else ''}{' '.join(teile)}>")

    def handle_endtag(self, tag):
        if tag in LEER:
            return
        namen = [t for t, _ in self._stapel]
        if tag not in namen:
            return
        while self._stapel:  # schlecht geschachteltes HTML: alles bis zum passenden Element schließen
            t, versteckt = self._stapel.pop()
            if versteckt:
                self._skip = max(0, self._skip - 1)
            if not self._skip and t in ERLAUBT and t not in WEG_MIT_INHALT:
                self.aus.append(f"</{t}>")
            if t == tag:
                break

    def handle_data(self, data):
        if not self._skip:
            self.aus.append(escape(data))


def aufbereiten(roh: bytes):
    """Gibt (sauberes HTML, Bildquellen, cid-Inhalte {cid: bytes}, Zahl blockierter Tracking-Pixel) zurück; HTML ist None ohne HTML-Teil."""
    m = email.message_from_bytes(roh, policy=email.policy.default)
    teil = m.get_body(preferencelist=("html",))
    if teil is None:
        return None, [], {}, 0
    b = Bereiniger()
    b.feed(teil.get_content())
    b.close()
    cids = {}
    for t in m.walk():
        cid = (t.get("Content-ID") or "").strip("<> \r\n")
        if cid and t.get_content_maintype() == "image":
            cids[cid] = t.get_payload(decode=True) or b""
    return "".join(b.aus), b.quellen, cids, b.tracker


def _oeffentlich(host: str) -> bool:
    """Nur Adressen im Internet: nichts aus dem Heimnetz oder von diesem Rechner abrufen."""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    return all(ipaddress.ip_address(i[4][0]).is_global for i in infos)


class _Umleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urlparse(newurl)
        if u.scheme not in ("http", "https") or not _oeffentlich(u.hostname or ""):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def herunterladen(url: str, zeit: float = 10) -> bytes | None:
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not _oeffentlich(u.hostname or ""):
        return None
    try:
        with urllib.request.build_opener(_Umleitung).open(urllib.request.Request(url, headers={"User-Agent": "Visual Death Mail"}), timeout=zeit) as r:
            if not (r.headers.get_content_type() or "").startswith("image/"):
                return None
            daten = r.read(MAX_BILD + 1)
            return daten if len(daten) <= MAX_BILD else None
    except Exception:  # noqa: BLE001 – ein fehlendes Bild darf die Mail nicht verhindern
        return None


def bilder_holen(quellen: list[str], cids: dict[str, bytes]) -> dict[int, bytes]:
    """Nummer → Bilddaten, aus der Mail selbst (cid:) oder aus dem Netz."""
    aus = {}
    for i, q in enumerate(quellen):
        daten = cids.get(q[4:].strip("<>")) if q.lower().startswith("cid:") else herunterladen(q)
        if daten:
            aus[i] = daten
    return aus


# ----- Dunkle Ansicht: Farben der Mail umkehren (Helligkeit spiegeln, Farbton bleibt), wie der dunkle Lesemodus in Thunderbird -----
import colorsys
import re

BENANNT = {"white": "#ffffff", "black": "#000000", "gray": "#808080", "grey": "#808080", "silver": "#c0c0c0", "red": "#ff0000", "blue": "#0000ff",
           "green": "#008000", "orange": "#ffa500", "yellow": "#ffff00", "navy": "#000080", "transparent": "transparent"}
_HEX = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_FARBE = re.compile(r"(?<![\w-])(?:white|black|gr[ae]y|silver|red|blue|green|orange|yellow|navy)(?![\w-])", re.I)


def _umkehren(hexwert: str) -> str:
    h = hexwert.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, hell, sat = colorsys.rgb_to_hls(r, g, b)
    hell = 1 - hell
    hell = min(0.93, max(0.1, hell)) if sat < 0.15 else min(0.85, max(0.2, hell))  # Grautöne nicht ganz schwarz/weiß, Farben nicht zu dunkel
    r, g, b = colorsys.hls_to_rgb(hue, hell, sat)
    return "#{:02x}{:02x}{:02x}".format(round(r * 255), round(g * 255), round(b * 255))


def farben_umkehren(text: str) -> str:
    text = _FARBE.sub(lambda m: BENANNT.get(m.group(0).lower(), m.group(0)), text)
    return _HEX.sub(lambda m: _umkehren(m.group(0)), text)


def dunkel_machen(html: str) -> str:
    """Kehrt Farben in Attributen und Stilen um; der Text außerhalb von Tags bleibt unberührt."""
    def tag(m):
        return farben_umkehren(m.group(0))
    return re.sub(r"<[^>]+>", tag, html)
