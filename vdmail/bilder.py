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
MAX_BILD = 4_000_000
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

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in WEG_MIT_INHALT:
            self._skip += 1
            return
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
        self.aus.append(f"<{tag}{' ' if teile else ''}{' '.join(teile)}>")

    def handle_endtag(self, tag):
        if tag in WEG_MIT_INHALT:
            self._skip = max(0, self._skip - 1)
        elif not self._skip and tag in ERLAUBT and tag not in ("img", "br", "hr"):
            self.aus.append(f"</{tag}>")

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
