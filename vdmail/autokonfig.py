"""Konto-Einrichtung wie bei Thunderbird: zur Adresse die Server finden (eingebaute Liste, Mozilla-Datenbank, Konfiguration des
Anbieters selbst, MX-Eintrag, Ausprobieren) und die Anmeldung prüfen. Verschlüsselung ist Pflicht, Klartext-Server werden übergangen."""
import imaplib
import smtplib
import socket
import ssl
import subprocess
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

MOZILLA_DB = "https://autoconfig.thunderbird.net/v1.1/{domain}"
MAX_XML = 200_000


@dataclass
class Konfig:
    imap_host: str = ""
    imap_port: int = 993
    imap_sicherheit: str = "ssl"       # ssl | starttls
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_sicherheit: str = "ssl"
    benutzer: str = ""                 # fertiger Benutzername (meist die Adresse)
    oauth: str = ""                    # "google" | "microsoft" | "" (Kennwort)
    quelle: str = ""                   # woher die Angaben stammen (für die Anzeige)
    hinweis: str = field(default="")


def _k(imap, smtp, imap_port=993, smtp_port=465, smtp_sicherheit="ssl", quelle="eingebaut", oauth="", hinweis=""):
    return Konfig(imap, imap_port, "ssl" if imap_port != 143 else "starttls", smtp, smtp_port, smtp_sicherheit, "", oauth, quelle, hinweis)


EINGEBAUT = {
    "gmail.com": _k("imap.gmail.com", "smtp.gmail.com", oauth="google", hinweis="Gmail: am besten „Mit Google anmelden“, dann brauchst du kein Kennwort."),
    "googlemail.com": _k("imap.gmail.com", "smtp.gmail.com", oauth="google", hinweis="Gmail: am besten „Mit Google anmelden“, dann brauchst du kein Kennwort."),
    "gmx.de": _k("imap.gmx.net", "mail.gmx.net", hinweis="GMX verlangt ein App-Kennwort (in den GMX-Einstellungen anlegen)."),
    "gmx.net": _k("imap.gmx.net", "mail.gmx.net", hinweis="GMX verlangt ein App-Kennwort (in den GMX-Einstellungen anlegen)."),
    "web.de": _k("imap.web.de", "smtp.web.de", hinweis="WEB.DE verlangt ein App-Kennwort."),
    "outlook.com": _k("outlook.office365.com", "smtp.office365.com", smtp_port=587, smtp_sicherheit="starttls", oauth="microsoft",
                      hinweis="Microsoft erlaubt die Anmeldung mit Kennwort nur noch mit App-Kennwort; die Anmeldung über Microsoft selbst ist noch nicht eingebaut."),
    "hotmail.com": _k("outlook.office365.com", "smtp.office365.com", smtp_port=587, smtp_sicherheit="starttls", oauth="microsoft"),
    "live.de": _k("outlook.office365.com", "smtp.office365.com", smtp_port=587, smtp_sicherheit="starttls", oauth="microsoft"),
    "icloud.com": _k("imap.mail.me.com", "smtp.mail.me.com", smtp_port=587, smtp_sicherheit="starttls", hinweis="iCloud verlangt ein App-Kennwort."),
    "t-online.de": _k("secureimap.t-online.de", "securesmtp.t-online.de", hinweis="T-Online: E-Mail-Passwort im Kundencenter anlegen."),
    "yahoo.com": _k("imap.mail.yahoo.com", "smtp.mail.yahoo.com", hinweis="Yahoo verlangt ein App-Kennwort."),
    "yahoo.de": _k("imap.mail.yahoo.com", "smtp.mail.yahoo.com", hinweis="Yahoo verlangt ein App-Kennwort."),
    "posteo.de": _k("posteo.de", "posteo.de", smtp_port=587, smtp_sicherheit="starttls"),
    "mailbox.org": _k("imap.mailbox.org", "smtp.mailbox.org"),
    "ionos.de": _k("imap.ionos.de", "smtp.ionos.de", smtp_port=587, smtp_sicherheit="starttls"),
    "1und1.de": _k("imap.1und1.de", "smtp.1und1.de", smtp_port=587, smtp_sicherheit="starttls"),
    "freenet.de": _k("mx.freenet.de", "mx.freenet.de", smtp_port=587, smtp_sicherheit="starttls"),
}
# MX-Rechner großer Anbieter → deren Domain (Google Workspace, Microsoft 365 …)
MX_ANBIETER = (("google.com", "gmail.com"), ("googlemail.com", "gmail.com"), ("outlook.com", "outlook.com"), ("protection.outlook.com", "outlook.com"))


def domain_von(adresse: str) -> str:
    return adresse.strip().rsplit("@", 1)[-1].lower().strip(".") if "@" in adresse else ""


def _http(url: str) -> str | None:
    """Nur HTTPS, kurze Wartezeit, begrenzte Größe: so kann ein Anbieter-Server nichts Unerwartetes einschleusen."""
    if not url.startswith("https://"):
        return None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Visual Death Mail"}), timeout=6) as a:
            return a.read(MAX_XML).decode("utf-8", "replace")
    except (urllib.error.URLError, OSError, ValueError):
        return None


def _benutzer(vorlage: str, adresse: str) -> str:
    lokal, _, dom = adresse.partition("@")
    return (vorlage or "%EMAILADDRESS%").replace("%EMAILADDRESS%", adresse).replace("%EMAILLOCALPART%", lokal).replace("%EMAILDOMAIN%", dom)


def mozilla_lesen(text: str, adresse: str) -> Konfig | None:
    """Liest eine Konfiguration im Format der Mozilla-Anbieterdatenbank (autoconfig, Version 1.1)."""
    try:
        wurzel = ET.fromstring(text)
    except ET.ParseError:
        return None
    anbieter = wurzel.find("emailProvider")
    if anbieter is None:
        return None

    def server(art, typ):
        gefunden = []
        for s in anbieter.findall(art):
            sicher = (s.findtext("socketType") or "").upper()
            host, port = (s.findtext("hostname") or "").strip(), s.findtext("port") or ""
            if s.get("type") != typ or sicher not in ("SSL", "STARTTLS") or not host or not port.isdigit():
                continue  # Klartext und andere Protokolle (POP3) kommen nicht infrage
            gefunden.append((0 if sicher == "SSL" else 1, host, int(port), "ssl" if sicher == "SSL" else "starttls",
                             _benutzer(s.findtext("username") or "", adresse), (s.findtext("authentication") or "").lower()))
        return sorted(gefunden, key=lambda x: x[0])

    imap, smtp = server("incomingServer", "imap"), server("outgoingServer", "smtp")
    if not imap or not smtp:
        return None
    i, s = imap[0], smtp[0]
    return Konfig(i[1], i[2], i[3], s[1], s[2], s[3], i[4], "google" if "oauth" in i[5] else "", "Mozilla-Anbieterdatenbank")


def mx_domain(domain: str, dig=None) -> str:
    """Hauptrechner des MX-Eintrags (ohne Punkt am Ende); leer, wenn nichts gefunden."""
    try:
        r = (dig or (lambda d: subprocess.run(["dig", "+short", "+time=3", "+tries=1", "MX", d], capture_output=True, text=True, timeout=8).stdout))(domain)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    zeilen = sorted((int(z.split()[0]), z.split()[1].rstrip(".").lower()) for z in r.splitlines() if len(z.split()) == 2 and z.split()[0].isdigit())
    return zeilen[0][1] if zeilen else ""


def _verbindbar(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=3):
            return True
    except OSError:
        return False


def finden(adresse: str, holen=_http, dig=None, verbindbar=_verbindbar) -> Konfig | None:
    """Server zur Adresse suchen. Reihenfolge: eingebaute Liste, Mozilla-Datenbank, Konfiguration des Anbieters, MX-Anbieter, Raten."""
    domain = domain_von(adresse)
    if not domain or "." not in domain:
        return None
    adr = adresse.strip()

    def mit_benutzer(k: Konfig, adr_=adr) -> Konfig:
        return Konfig(**{**k.__dict__, "benutzer": k.benutzer or adr_})

    if domain in EINGEBAUT:
        return mit_benutzer(EINGEBAUT[domain])
    for url, quelle in ((MOZILLA_DB.format(domain=domain), "Mozilla-Anbieterdatenbank"),
                        (f"https://autoconfig.{domain}/mail/config-v1.1.xml", f"Konfiguration von {domain}"),
                        (f"https://{domain}/.well-known/autoconfig/mail/config-v1.1.xml", f"Konfiguration von {domain}")):
        text = holen(url)
        k = mozilla_lesen(text, adr) if text else None
        if k:
            k.quelle = quelle
            return mit_benutzer(k)
    mx = mx_domain(domain, dig)
    if mx:
        for ende, ziel in MX_ANBIETER:
            if mx == ende or mx.endswith("." + ende):
                k = EINGEBAUT[ziel]
                return mit_benutzer(Konfig(**{**k.__dict__, "quelle": f"über den MX-Eintrag ({ende})"}))
        anbieter = ".".join(mx.split(".")[-2:])
        if anbieter != domain:
            text = holen(MOZILLA_DB.format(domain=anbieter))
            k = mozilla_lesen(text, adr) if text else None
            if k:
                k.quelle = f"Mozilla-Anbieterdatenbank (über {anbieter})"
                return mit_benutzer(k)
    # Raten: gängige Rechnernamen, nur verschlüsselte Ports
    imap_host = next((h for h in (f"imap.{domain}", f"mail.{domain}", domain, mx) if h and verbindbar(h, 993)), "")
    if not imap_host:
        return None
    smtp = next(((h, p, s) for h in (f"smtp.{domain}", f"mail.{domain}", domain, mx) if h
                 for p, s in ((465, "ssl"), (587, "starttls")) if verbindbar(h, p)), None)
    if not smtp:
        return None
    return mit_benutzer(Konfig(imap_host, 993, "ssl", smtp[0], smtp[1], smtp[2], "", "", "geraten (gängige Rechnernamen)"))


def pruefen(k: Konfig, adresse: str, kennwort: str, benutzer: str = "") -> tuple[bool, str]:
    """Meldet sich am Eingangs- und am Ausgangsserver an. Rückgabe: (ok, deutsche Meldung)."""
    benutzer = benutzer or k.benutzer or adresse
    ctx = ssl.create_default_context()
    try:
        if k.imap_sicherheit == "starttls" or k.imap_port == 143:
            i = imaplib.IMAP4(k.imap_host, k.imap_port, timeout=15)
            i.starttls(ssl_context=ctx)
        else:
            i = imaplib.IMAP4_SSL(k.imap_host, k.imap_port, ssl_context=ctx, timeout=15)
        try:
            i.login(benutzer, kennwort)
        finally:
            try:
                i.logout()
            except (imaplib.IMAP4.error, OSError):
                pass
    except imaplib.IMAP4.error as e:
        return False, f"Eingangsserver ({k.imap_host}) lehnt die Anmeldung ab: {_kurz(e)}"
    except (OSError, ssl.SSLError) as e:
        return False, f"Eingangsserver ({k.imap_host}:{k.imap_port}) nicht erreichbar: {_kurz(e)}"
    try:
        if k.smtp_sicherheit == "ssl" and k.smtp_port != 587:
            s = smtplib.SMTP_SSL(k.smtp_host, k.smtp_port, context=ctx, timeout=15)
        else:
            s = smtplib.SMTP(k.smtp_host, k.smtp_port, timeout=15)
            s.starttls(context=ctx)
        try:
            s.login(benutzer, kennwort)
        finally:
            try:
                s.quit()
            except (smtplib.SMTPException, OSError):
                pass
    except smtplib.SMTPAuthenticationError as e:
        return False, f"Ausgangsserver ({k.smtp_host}) lehnt die Anmeldung ab: {_kurz(e)}"
    except (smtplib.SMTPException, OSError, ssl.SSLError) as e:
        return False, f"Ausgangsserver ({k.smtp_host}:{k.smtp_port}) nicht nutzbar: {_kurz(e)}"
    return True, "Anmeldung an Eingangs- und Ausgangsserver erfolgreich."


def _kurz(e: Exception) -> str:
    t = e.args[0] if e.args else str(e)
    t = t.decode("utf-8", "replace") if isinstance(t, bytes) else str(t)
    return t.strip().replace("\n", " ")[:140]
