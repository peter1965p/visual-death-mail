"""Mails per IMAP holen und senden per SMTP. Verbindungen werden von außen übergeben, damit alles ohne Netz testbar bleibt."""
import base64
import imaplib
import mimetypes
import re
import smtplib
import ssl
import time
from pathlib import Path
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from . import google, mailleser

MAX_MAILGROESSE = 25 * 1024 * 1024


LISTE = re.compile(r'^\((?P<flags>[^)]*)\)\s+(?:"(?:[^"\\]|\\.)*"|NIL)\s+(?P<name>.+)$')


def utf7_dekodieren(name: str) -> str:
    """IMAP-Ordnernamen sind „modifiziertes UTF-7“ („Entw&APw-rfe“ = „Entwürfe“); nur für die Anzeige."""
    def teil(m):
        if m.group(1) == "":
            return "&"
        b = m.group(1).replace(",", "/")
        try:
            return base64.b64decode(b + "=" * (-len(b) % 4)).decode("utf-16-be")
        except (ValueError, UnicodeError):
            return m.group(0)
    return re.sub(r"&([^-]*)-", teil, name)


def ordner_namen(imap) -> list[str]:
    """Ordnerliste des Servers (so, wie der Server sie nennt, ohne Anführungszeichen); nur auswählbare Ordner."""
    typ, daten = imap.list()
    namen = []
    for z in daten or []:
        z = z.decode("utf-8", "replace") if isinstance(z, bytes) else z
        m = LISTE.match(z.strip())
        if not m or "\\noselect" in m.group("flags").lower():
            continue
        n = m.group("name").strip()
        if n.startswith('"') and n.endswith('"') and len(n) >= 2:
            n = n[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        if n:
            namen.append(n)
    return namen


def ordner_reihenfolge(namen: list[str]) -> list[str]:
    """Posteingang zuerst, dann Gesendetes und Entwürfe, Spam und Papierkorb ganz zuletzt."""
    def rang(n):
        k = n.lower()
        if k == "inbox":
            return 0
        if any(w in k for w in ("junk", "spam", "trash", "papierkorb", "deleted", "gelöscht", "geloescht")):
            return 3
        if any(w in k for w in ("sent", "gesendet", "draft", "entw")):
            return 1
        return 2
    return sorted(namen, key=lambda n: (rang(n), n.lower()))


def neue_holen(imap, speicher, konto: int, ordner_name: str, ordner: int, grenze: int = 300, fortschritt=lambda n, von: None, charge: int = 10) -> int:
    """Holt alle Mails mit höherer UID als die zuletzt gespeicherte (höchstens `grenze` der neuesten), je `charge` Mails in einer
    Anfrage. Gibt die Zahl der neuen Mails zurück; nach jeder Charge steht alles in der Datenbank."""
    typ, _ = imap.select('"' + ordner_name.replace("\\", "\\\\").replace('"', '\\"') + '"', readonly=True)
    if typ != "OK":
        return 0
    letzte = speicher.hoechste_uid(ordner)
    typ, daten = imap.uid("SEARCH", None, f"UID {letzte + 1}:*")
    uids = sorted(int(u) for u in (daten[0] or b"").split() if int(u) > letzte)
    uids = uids[-grenze:]
    neu = 0
    for start in range(0, len(uids), charge):
        gruppe = uids[start:start + charge]
        typ, teile = imap.uid("FETCH", ",".join(map(str, gruppe)), "(UID FLAGS BODY.PEEK[])")
        if typ != "OK":
            continue
        gelesen = []   # erst alles lesen (das dauert), dann in einem Rutsch schreiben: die Datenbank ist nur kurz gesperrt
        for teil in teile or []:
            if not isinstance(teil, tuple):
                continue
            kopf, roh = teil
            m = re.search(rb"UID (\d+)", kopf)
            if not m or len(roh) > MAX_MAILGROESSE:
                continue
            gelesen.append((int(m.group(1)), mailleser.lesen(roh), b"\\Seen" in kopf))
        for uid, mail, gesehen in gelesen:
            if speicher.speichern(konto, ordner, uid, mail, gesehen):
                neu += 1
        speicher.fertig()
        fortschritt(min(start + charge, len(uids)), len(uids))
    return neu


def roh_holen(imap, ordner_name: str, uid: int) -> bytes:
    """Holt eine einzelne Mail komplett vom Server (für Anhänge); schreibt nichts."""
    typ, _ = imap.select(f'"{ordner_name}"', readonly=True)
    if typ != "OK":
        raise RuntimeError("Ordner nicht lesbar.")
    typ, teile = imap.uid("FETCH", str(uid), "(BODY.PEEK[])")
    for t in teile or []:
        if isinstance(t, tuple):
            return t[1]
    raise RuntimeError("Mail nicht mehr auf dem Server.")


def verschieben(imap, quelle: str, uid: int, ziel: str):
    """Verschiebt eine Mail auf dem Server (UID MOVE, sonst Kopieren + Löschmarke + Entfernen). Wirft bei jedem Fehler."""
    typ, _ = imap.select(f'"{quelle}"')
    if typ != "OK":
        raise RuntimeError("Ordner nicht lesbar.")
    # imaplib liefert die Fähigkeiten als Text (str), andere Clients/Ersatzobjekte als Bytes: beides verstehen
    kann_move = "MOVE" in " ".join(c.decode("ascii", "replace") if isinstance(c, bytes) else str(c) for c in imap.capabilities).upper().split()
    if kann_move:
        typ, antwort = imap.uid("MOVE", str(uid), f'"{ziel}"')
        if typ != "OK":
            raise RuntimeError(f"Verschieben abgelehnt: {antwort}"[:200])
        return
    typ, antwort = imap.uid("COPY", str(uid), f'"{ziel}"')
    if typ != "OK":
        raise RuntimeError(f"Kopieren abgelehnt: {antwort}"[:200])
    imap.uid("STORE", str(uid), "+FLAGS.SILENT", r"(\Deleted)")
    imap.expunge()


def endgueltig_loeschen(imap, quelle: str, uid: int):
    """Löscht eine Mail auf dem Server endgültig (nur für Mails, die schon im Papierkorb liegen)."""
    typ, _ = imap.select(f'"{quelle}"')
    if typ != "OK":
        raise RuntimeError("Ordner nicht lesbar.")
    imap.uid("STORE", str(uid), "+FLAGS.SILENT", r"(\Deleted)")
    imap.expunge()


NICHT_NACHLADEN = re.compile(r"(all mail|alle nachrichten|spam|junk|trash|papierkorb|important|wichtig|starred|markiert|drafts|entw)", re.I)


def alte_holen(imap, speicher, konto: int, ordner_name: str, ordner: int, stueck: int = 100, charge: int = 20) -> int:
    """Holt ein Stück ältere Mails (rückwärts ab der ältesten gespeicherten). Gibt die Zahl der noch offenen UIDs zurück."""
    grenze = speicher.tiefste_uid(ordner)
    if grenze is None or grenze <= 1 or NICHT_NACHLADEN.search(utf7_dekodieren(ordner_name)):
        return 0
    typ, _ = imap.select('"' + ordner_name.replace("\\", "\\\\").replace('"', '\\"') + '"', readonly=True)
    if typ != "OK":
        return 0
    typ, daten = imap.uid("SEARCH", None, f"UID 1:{grenze - 1}")
    uids = sorted(int(u) for u in (daten[0] or b"").split() if int(u) < grenze)
    if not uids:
        speicher.tief_setzen(ordner, 1)
        return 0
    gruppe_alle = uids[-stueck:]
    for start in range(len(gruppe_alle), 0, -charge):
        gruppe = gruppe_alle[max(0, start - charge):start]
        typ, teile = imap.uid("FETCH", ",".join(map(str, gruppe)), "(UID FLAGS BODY.PEEK[])")
        if typ != "OK":
            raise RuntimeError("Server hat das Nachladen abgelehnt.")
        gelesen = []   # erst lesen, dann kurz schreiben (siehe neue_holen)
        for teil in teile or []:
            if not isinstance(teil, tuple):
                continue
            kopf, roh = teil
            m = re.search(rb"UID (\d+)", kopf)
            if m and len(roh) <= MAX_MAILGROESSE:
                gelesen.append((int(m.group(1)), mailleser.lesen(roh), b"\\Seen" in kopf))
        for uid, mail, gesehen in gelesen:
            speicher.speichern(konto, ordner, uid, mail, gesehen)
        speicher.tief_setzen(ordner, gruppe[0])  # auch übersprungene zählen als geprüft, sonst Endlosschleife
        speicher.fertig()
    return len(uids) - len(gruppe_alle)


def imap_verbinden(server: str, benutzer: str, kennwort: str | None = None, token: str | None = None, port: int = 993):
    """Sichere IMAP-Verbindung (TLS). Mit `token` Google/Microsoft per XOAUTH2, sonst mit Kennwort."""
    ctx = ssl.create_default_context()
    if port == 143:  # Klartext-Port: erst STARTTLS aushandeln, ohne Verschlüsselung wird nie angemeldet
        imap = imaplib.IMAP4(server, port, timeout=30)
        imap.starttls(ssl_context=ctx)
    else:
        imap = imaplib.IMAP4_SSL(server, port, ssl_context=ctx, timeout=30)
    if token:
        imap.authenticate("XOAUTH2", lambda _: google.xoauth2(benutzer, token).encode())
    else:
        imap.login(benutzer, kennwort or "")
    return imap


MAX_ANHANG = 25 * 1024 * 1024   # was die meisten Anbieter noch annehmen


def nachricht_bauen(von: str, an: str, betreff: str, text: str, in_antwort_auf: str | None = None,
                    cc: str = "", bcc: str = "", anhaenge=(), references: str = "", signatur_html: str = "", bilder=None) -> EmailMessage:
    """Baut die Mail. `anhaenge`: Dateipfade. `bilder`: {Platzhalter im Text wie „[Bild 1]“: PNG-Datei}, sie erscheinen an dieser Stelle. Bcc steht nicht in der gesendeten Mail (send_message nimmt es heraus und liefert trotzdem aus)."""
    if any(z in f"{an}{betreff}{von}{cc}{bcc}{in_antwort_auf or ''}{references}" for z in "\r\n"):
        raise ValueError("Zeilenumbruch in Kopfzeile (Einschleusung) abgelehnt.")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = von, an, betreff
    if cc.strip():
        m["Cc"] = cc.strip()
    if bcc.strip():
        m["Bcc"] = bcc.strip()
    m["Date"], m["Message-ID"] = formatdate(localtime=True), make_msgid(domain=von.split("@")[-1].strip("> ") or "localhost")
    if in_antwort_auf:
        m["In-Reply-To"] = in_antwort_auf
        m["References"] = (references + " " + in_antwort_auf).strip()
    gesamt = 0
    bilder = {marke: Path(p).read_bytes() for marke, p in (bilder or {}).items() if marke in text}
    if signatur_html.strip() or bilder:
        # Text und HTML nebeneinander; das Logo der Signatur hängt als eingebettetes Bild am HTML-Teil
        from . import signatur as sig
        html, eingebettet = sig.bilder_einbetten(signatur_html)
        m.set_content(text.rstrip() + f"\n\n{sig.TRENNER}\n" + sig.als_text(signatur_html) if signatur_html.strip() else text)
        ganz = sig.nachricht_html(text, html)
        for i, (marke, roh) in enumerate(bilder.items(), 1):
            cid = f"bild{i}.{make_msgid(domain='vdmail').strip('<>')}"
            ganz = ganz.replace(marke, f'<img src="cid:{cid}" alt="{marke.strip("[]")}" style="max-width:100%;height:auto">')
            eingebettet.append((cid, roh, "png"))
            gesamt += len(roh)
        m.add_alternative(ganz, subtype="html")
        for cid, roh, art in eingebettet:
            m.get_payload()[1].add_related(roh, "image", art, cid=f"<{cid}>", disposition="inline")
    else:
        m.set_content(text)
    if gesamt > MAX_ANHANG:
        raise ValueError(f"Die Bilder sind zusammen größer als {MAX_ANHANG // (1024 * 1024)} MB; die meisten Anbieter lehnen das ab.")
    for pfad in anhaenge:
        p = Path(pfad)
        daten = p.read_bytes()
        gesamt += len(daten)
        if gesamt > MAX_ANHANG:
            raise ValueError(f"Die Anhänge sind zusammen größer als {MAX_ANHANG // (1024 * 1024)} MB; die meisten Anbieter lehnen das ab.")
        art = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        haupt, _, unter = art.partition("/")
        m.add_attachment(daten, maintype=haupt, subtype=unter or "octet-stream", filename=p.name)
    return m


def in_gesendet_ablegen(imap, ordner: str, nachricht: EmailMessage) -> None:
    """Legt eine Kopie im Gesendet-Ordner ab (Gmail macht das beim Senden selbst, die meisten anderen Anbieter nicht)."""
    roh = nachricht.as_bytes()
    typ, _ = imap.append(f'"{ordner}"', "\\Seen", imaplib.Time2Internaldate(time.time()), roh)
    if typ != "OK":
        raise imaplib.IMAP4.error("Der Server hat die Kopie nicht angenommen.")


def senden(smtp, nachricht: EmailMessage):
    """Schickt eine Nachricht über eine geöffnete SMTP-Verbindung."""
    smtp.send_message(nachricht)


def _smtp_offnen(server: str, port: int):
    """465 = TLS von Anfang an, sonst (587, 25) STARTTLS; ohne Verschlüsselung wird nie angemeldet."""
    ctx = ssl.create_default_context()
    if port == 465:
        return smtplib.SMTP_SSL(server, port, context=ctx, timeout=30)
    s = smtplib.SMTP(server, port, timeout=30)
    s.ehlo()
    s.starttls(context=ctx)
    s.ehlo()
    return s


def smtp_verbinden(server: str, benutzer: str, kennwort: str, port: int = 465):
    s = _smtp_offnen(server, port)
    s.login(benutzer, kennwort)
    return s


def smtp_verbinden_oauth(server: str, benutzer: str, token: str, port: int = 465):
    """SMTP-Anmeldung mit Zugriffs-Token (XOAUTH2), für Google-Konten."""
    s = _smtp_offnen(server, port)
    s.ehlo()
    code, antwort = s.docmd("AUTH", "XOAUTH2 " + base64.b64encode(google.xoauth2(benutzer, token).encode()).decode())
    if code != 235:
        s.close()
        raise smtplib.SMTPAuthenticationError(code, antwort)
    return s
