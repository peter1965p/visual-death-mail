"""Mails ohne Browser-Engine lesen: Kopfzeilen, Text (auch aus HTML), Anhänge, Tracking-Pixel.
HTML wird zu sauberem Text mit Links; Bilder und Skripte werden nie geladen."""
import email
import email.policy
import re
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from html.parser import HTMLParser

BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote", "hr", "section", "article"}
TRACKER_WORTE = re.compile(r"(track|pixel|beacon|open\.(gif|png)|/o/|click\.|emltrk|mailtrack|mandrillapp|sendgrid\.net/wf/open)", re.I)


class HtmlZuText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.teile, self.skip, self.links, self.tracker, self.bilder = [], 0, [], False, 0
        self._href = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "head", "title"):
            self.skip += 1
        elif tag == "img":
            self.bilder += 1
            quelle = a.get("src") or ""
            klein = (a.get("width") in ("1", "0") or a.get("height") in ("1", "0")
                     or "width:1px" in (a.get("style") or "").replace(" ", "") or "display:none" in (a.get("style") or "").replace(" ", ""))
            if quelle.startswith(("http://", "https://")) and (klein or TRACKER_WORTE.search(quelle)):
                self.tracker = True
            alt = (a.get("alt") or "").strip()
            if alt and not klein:
                self.teile.append(f"[Bild: {alt}]")
        elif tag == "a":
            self._href = a.get("href")
        elif tag == "li":
            self.teile.append("\n• ")
        elif tag in BLOCK:
            self.teile.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head", "title"):
            self.skip = max(0, self.skip - 1)
        elif tag == "a" and self._href:
            h = self._href.strip()
            if h.startswith(("http://", "https://")):
                self.teile.append(f" ({h})")
            self._href = None
        elif tag in BLOCK:
            self.teile.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.teile.append(re.sub(r"\s+", " ", data))

    def text(self):
        t = "".join(self.teile)
        t = re.sub(r"[ \t]+\n", "\n", t)
        t = re.sub(r"\n[ \t]+", "\n", t)
        return re.sub(r"\n{3,}", "\n\n", t).strip()


def html_zu_text(html: str) -> tuple[str, bool]:
    p = HtmlZuText()
    try:
        p.feed(html)
        p.close()
    except Exception:  # noqa: BLE001 – kaputtes HTML darf nie das Lesen verhindern
        return re.sub(r"<[^>]+>", " ", html), False
    return p.text(), p.tracker


def anhang_teile(m) -> list:
    """Anhänge; dazu eine Einladung, die nur als zweite Darstellung im Mailtext steckt (steht hinten, damit Nummern stabil bleiben)."""
    teile = list(m.iter_attachments())
    if not any(t.get_content_type() in ("text/calendar", "application/ics") or (t.get_filename() or "").lower().endswith(".ics") for t in teile):
        teile += [t for t in m.walk() if t.get_content_type() == "text/calendar" and t not in teile][:1]
    return teile


def lesen(roh: bytes) -> dict:
    """Zerlegt eine Mail (RFC 822) in ein Wörterbuch für Speicher und Oberfläche."""
    m = email.message_from_bytes(roh, policy=email.policy.default)
    name, adresse = parseaddr(str(m.get("From", "")))
    try:
        datum = int(parsedate_to_datetime(str(m["Date"])).timestamp())
    except (TypeError, ValueError):
        datum = None
    text_teil = m.get_body(preferencelist=("plain",))
    html_teil = m.get_body(preferencelist=("html",))
    tracker = False
    text = ""
    if text_teil is not None:
        try:
            text = text_teil.get_content()
        except (LookupError, UnicodeError):
            text = ""
    if html_teil is not None:
        try:
            ht, tracker = html_zu_text(html_teil.get_content())
        except (LookupError, UnicodeError):
            ht = ""
        if len(text.strip()) < 40 or (text_teil is None):
            text = ht or text
    anhaenge = []
    for teil in anhang_teile(m):
        n = teil.get_filename() or ("einladung.ics" if teil.get_content_type() == "text/calendar" else f"Anhang ({teil.get_content_type()})")
        anhaenge.append(n)
    an = ", ".join(f"{n} <{a}>" if n else a for n, a in getaddresses([str(m.get("To", ""))]))
    return {"msgid": str(m.get("Message-ID", "")).strip(), "von": name or adresse, "von_adresse": adresse, "an": an,
            "betreff": str(m.get("Subject", "")).strip() or "(ohne Betreff)", "datum": datum, "text": re.sub(r"\n[ \t]*(?:\n[ \t]*)+", "\n\n", text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")).strip(),
            "anhaenge": anhaenge, "tracker": tracker, "antworten_an": str(m.get("Reply-To", "")) or adresse}


def antwort_entwurf(n, eigene_adresse: str = "") -> dict:
    """Antwort auf eine gespeicherte Nachricht: Empfänger, „Re:“-Betreff und zitierter Text."""
    betreff = n["betreff"] or ""
    if not re.match(r"(re|aw)\s*:", betreff, re.I):
        betreff = "Re: " + betreff
    zitat = "\n".join("> " + z for z in (n["text"] or "").splitlines()[:60])
    return {"an": n["von_adresse"], "betreff": betreff, "text": f"\n\n{n['von']} schrieb:\n{zitat}"}


def anhang_holen(roh: bytes, nummer: int) -> tuple[str, bytes]:
    """Name und Inhalt des Anhangs Nr. `nummer` (Reihenfolge wie in `lesen`)."""
    m = email.message_from_bytes(roh, policy=email.policy.default)
    teil = anhang_teile(m)[nummer]
    name = (teil.get_filename() or f"anhang-{nummer + 1}").replace("/", "_").replace("\\", "_")
    return name, teil.get_payload(decode=True) or b""
