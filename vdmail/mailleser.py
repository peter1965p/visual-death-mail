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
        self._ab = 0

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
            # Bilder erscheinen im Text gar nicht; „[Bild: …]“ war nur Lärm (Logos, Trenner, Icons)
        elif tag == "a":
            self._href = a.get("href")
            self._ab = len(self.teile)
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
                sichtbar = re.sub(r"\s+", " ", "".join(self.teile[self._ab:])).strip()
                if not sichtbar:
                    self.teile[self._ab:] = [h]                      # Link nur aus einem Bild: die Adresse selbst
                elif not re.search(r"https?://|www\.", sichtbar) or _anderes_ziel(sichtbar, h):
                    # „[Text](Adresse)“: die Anzeige macht daraus einen anklickbaren Text ohne die lange Adresse dahinter
                    self.teile[self._ab:] = [f"[{sichtbar.replace('[', '(').replace(']', ')')}]({h.replace(' ', '%20').replace(')', '%29')})"]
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


def _anderes_ziel(sichtbar: str, ziel: str) -> bool:
    """Zeigt der Linktext eine andere Domain als die, zu der er führt? Dann das Ziel behalten, damit der Betrugsfilter es sieht."""
    from .betrug import _domain
    s = re.search(r"(?:https?://|www\.)([\w.-]+\.\w{2,})", sichtbar)
    return bool(s) and _domain(s.group(1)) != _domain(ziel)


MD_LINK = re.compile(r"\[([^\[\]\n]{1,200})\]\((https?://[^)\s]+)\)")
INLINE = "\x1f"   # Vorsatz im gespeicherten Anhangsnamen: eingebettetes Bild, wird in der Anhangsliste nicht gezeigt


def klartext(text: str) -> str:
    """„[Text](Adresse)“ wieder als „Text (Adresse)“ – für Antworten und Weiterleitungen, wo es kein anklickbares Anzeigen gibt."""
    return MD_LINK.sub(lambda m: f"{m.group(1)} ({m.group(2)})", text or "")


def ist_eingebettet(teil) -> bool:
    """Bild, das im Mailtext selbst steht (Logo, Banner) und kein Anhang im eigentlichen Sinn ist."""
    if teil.get_content_maintype() != "image":
        return False
    return teil.get_content_disposition() == "inline" or bool((teil.get("Content-ID") or "").strip())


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
        anhaenge.append((INLINE if ist_eingebettet(teil) else "") + n)
    an = ", ".join(f"{n} <{a}>" if n else a for n, a in getaddresses([str(m.get("To", ""))]))
    return {"msgid": str(m.get("Message-ID", "")).strip(), "von": name or adresse, "von_adresse": adresse, "an": an,
            "betreff": str(m.get("Subject", "")).strip() or "(ohne Betreff)", "datum": datum, "text": re.sub(r"\n[ \t]*(?:\n[ \t]*)+", "\n\n", text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")).strip(),
            "anhaenge": anhaenge, "tracker": tracker, "hat_html": html_teil is not None, "antworten_an": str(m.get("Reply-To", "")) or adresse}


def antwort_entwurf(n, eigene_adresse: str = "", alle: bool = False) -> dict:
    """Antwort auf eine gespeicherte Nachricht: Empfänger, „Re:“-Betreff und zitierter Text. `alle`: die übrigen Empfänger kommen in Cc."""
    betreff = n["betreff"] or ""
    if not re.match(r"(re|aw)\s*:", betreff, re.I):
        betreff = "Re: " + betreff
    zitat = "\n".join("> " + z for z in klartext(n["text"]).splitlines()[:60])
    an = n["von_adresse"]
    cc = ""
    if alle:
        eigene = {eigene_adresse.lower()} if eigene_adresse else set()
        vorhanden = {an.lower(), *eigene}
        rest = []
        for name, adr in getaddresses([n["an"] or ""]):
            if adr and adr.lower() not in vorhanden:
                vorhanden.add(adr.lower())
                rest.append(f"{name} <{adr}>" if name else adr)
        cc = ", ".join(rest)
    return {"an": an, "cc": cc, "betreff": betreff, "text": f"\n\n{n['von']} schrieb:\n{zitat}", "msgid": n["msgid"] or ""}


def weiterleiten_entwurf(n) -> dict:
    """Weiterleitung: „Fwd:“-Betreff und die Original-Mail unter einer Kopfzeile; der Empfänger bleibt leer."""
    betreff = n["betreff"] or ""
    if not re.match(r"(fwd?|wg)\s*:", betreff, re.I):
        betreff = "Fwd: " + betreff
    kopf = f"---------- Weitergeleitete Nachricht ----------\nVon: {n['von']}\nBetreff: {n['betreff'] or ''}\n"
    return {"an": "", "betreff": betreff, "text": f"\n\n{kopf}\n{n['text'] or ''}"}


def anhang_holen(roh: bytes, nummer: int) -> tuple[str, bytes]:
    """Name und Inhalt des Anhangs Nr. `nummer` (Reihenfolge wie in `lesen`)."""
    m = email.message_from_bytes(roh, policy=email.policy.default)
    teil = anhang_teile(m)[nummer]
    name = (teil.get_filename() or f"anhang-{nummer + 1}").replace("/", "_").replace("\\", "_")
    return name, teil.get_payload(decode=True) or b""


_URL = re.compile(r"(?:&lt;)?(https?://[^\s<>()]+?)(?:&gt;)?(?=[.,;:!?)]*(?:\s|$|&lt;|<))")
_MAIL = re.compile(r"(?<![\w@/.-])([\w.+-]+@[\w-]+(?:\.[\w-]+)+)")


def text_zu_html(text: str, blau: str = "#5aa0e6", dimm: str = "#9a9eab") -> str:
    """Macht aus einer reinen Textmail ordentliches HTML: Absätze statt doppelter Leerzeilen, zitierte Zeilen (>) eingerückt und
    gedämpft, Signatur nach „-- “ gedämpft, Links und Adressen anklickbar (spitze Klammern um Links fallen weg)."""
    import html as _h
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    text = re.sub(r"[\u200b\u200c\u200d\u034f\u00ad\ufeff]", "", text)

    def verlinken(zeile: str) -> str:
        zeile = re.sub(r"\s*<(?:mailto|tel):[^>\s]+>", "", zeile)  # Rest aus der Umwandlung von HTML in Text
        fertig = []

        def merken(m):
            fertig.append(f'<a style="color:{blau}" href="{_h.escape(m.group(2), quote=True)}">{_h.escape(m.group(1), quote=False)}</a>')
            return f"\x00{len(fertig) - 1}\x00"
        zeile = MD_LINK.sub(merken, zeile)
        rest = _verlinken_text(zeile)
        return re.sub(r"\x00(\d+)\x00", lambda m: fertig[int(m.group(1))], rest)

    def _verlinken_text(zeile: str) -> str:
        zeile = _h.escape(zeile, quote=False)
        zeile = _URL.sub(lambda m: f'<a style="color:{blau}" href="{m.group(1)}">{m.group(1)}</a>', zeile)
        return _MAIL.sub(lambda m: f'<a style="color:{blau}" href="mailto:{m.group(1)}">{m.group(1)}</a>' if "href" not in m.string[max(0, m.start() - 8):m.start()] else m.group(0), zeile)

    absaetze, jetzt, art = [], [], None  # art: Tiefe der Zitierung (0 = normal) oder "sig"

    def abschliessen():
        nonlocal jetzt
        if jetzt:
            inhalt = "<br>".join(verlinken(z) for z in jetzt)
            tiefe = art if isinstance(art, int) else 0
            if art == "sig":
                absaetze.append(f'<p style="margin:0 0 10px 0;color:{dimm}">{inhalt}</p>')
            elif tiefe:
                absaetze.append(f'<p style="margin:0 0 10px {14 * tiefe}px;color:{dimm}">{inhalt}</p>')
            else:
                absaetze.append(f'<p style="margin:0 0 10px 0">{inhalt}</p>')
            jetzt = []

    signatur = False
    for roh in text.split("\n"):
        zeile = roh.rstrip()
        if re.fullmatch(r"-- ?", zeile):
            abschliessen()
            signatur, art = True, "sig"
            continue
        if not zeile.strip():
            abschliessen()
            continue
        tiefe = 0
        m = re.match(r"^((?:>\s?)+)", zeile)
        if m and not signatur:
            tiefe = m.group(1).count(">")
            zeile = zeile[m.end():]
        neu_art = "sig" if signatur else tiefe
        if art != neu_art:
            abschliessen()
            art = neu_art
        jetzt.append(zeile)
    abschliessen()
    return "".join(absaetze)
