"""Beispielpostfach für den ersten Start und für Aufnahmen: erfundene Absender, erfundene Inhalte, nichts davon ist echt."""
import random
import time
from email.message import EmailMessage
from email.utils import formatdate

from . import mailleser

ABSENDER = [("Klara Neumann", "klara.neumann@beispiel-it.de"), ("Tim Brandt", "tim.brandt@nordwind.example"),
            ("Rechnungswesen Lichtblick", "rechnung@lichtblick-energie.example"), ("Stadtwerke Nordstadt", "service@stadtwerke-nordstadt.example"),
            ("Marie Köhler", "marie.koehler@werkstatt-koehler.example"), ("Deine Bank", "info@meine-bank.example"),
            ("Paketdienst Express", "sendung@paketdienst-express.example"), ("Jonas Weber", "jonas.weber@freelance-netz.example"),
            ("Codehaus", "no-reply@codehaus.example"), ("Newsletter Technik Aktuell", "redaktion@technik-aktuell.example")]
THEMEN = [("Angebot für das neue Rechenzentrum", "Hallo,\n\nanbei das besprochene Angebot. Könntest du bitte bis Freitag bestätigen, ob wir so starten können?\n\nViele Grüße"),
          ("Termin Donnerstag 14 Uhr", "Hi,\n\npasst dir Donnerstag um 14 Uhr für den Rückruf? Sag kurz Bescheid, dann schicke ich die Einladung.\n\nGruß"),
          ("Rechnung 2026-1187", "Guten Tag,\n\nIhre Rechnung über 84,90 € ist fällig am 15.12.2026. Bitte überweisen Sie den Betrag rechtzeitig."),
          ("Dein Paket kommt heute", "Dein Paket wird heute zwischen 13 und 16 Uhr zugestellt. Die Sendungsnummer lautet 7782 1190 2231."),
          ("Mahnung: offene Forderung", "Sehr geehrter Herr Päffgen,\n\nwir bitten dringend um Ausgleich der offenen Forderung bis zum 10.12.2026."),
          ("Neue Version veröffentlicht", "Version 4.2 ist da: schnellere Suche, neue Themes und viele Fehlerbehebungen."),
          ("Frage zu deinem Projekt", "Hallo Peter, kurze Frage: Läuft das Update schon auf dem Testsystem? Wir brauchen die Antwort morgen früh."),
          ("Zusage zur Einladung", "Vielen Dank für die Einladung, ich komme gern am Samstag. Soll ich etwas mitbringen?"),
          ("Kontoauszug Dezember", "Ihr Kontoauszug steht in Ihrem Postfach bereit. Aus Sicherheitsgründen enthält diese Mail keine Kontodaten."),
          ("Wochenrückblick Technik", "Diese Woche: Linux 7.3, ein neuer Rust-Compiler und die Frage, warum wir immer noch Passwörter benutzen.")]


def _mail(von, betreff, text, tage: float, html=False, anhang=False, tracker=False):
    m = EmailMessage()
    m["From"], m["To"] = f"{von[0]} <{von[1]}>", "peter@beispiel.example"
    m["Subject"], m["Date"] = betreff, formatdate(time.time() - tage * 86400)
    m["Message-ID"] = f"<{random.randrange(10**9)}@demo.example>"
    if html:
        pixel = '<img src="https://track.mailer.example/o/pixel.gif" width="1" height="1">' if tracker else ""
        m.set_content(text)
        m.add_alternative("<html><body><h2>%s</h2><p>%s</p><ul><li>Punkt eins</li><li>Punkt zwei</li></ul>"
                          '<p><a href="https://beispiel.example/lesen">Online lesen</a></p>%s</body></html>'
                          % (betreff, text.replace("\n", "<br>"), pixel), subtype="html")
    else:
        m.set_content(text)
    if anhang:
        m.add_attachment(b"%PDF-1.4 demo", maintype="application", subtype="pdf", filename="Dokument.pdf")
    return m.as_bytes()


def fuellen(speicher, anzahl: int = 360, zufall: int = 7):
    random.seed(zufall)
    konto = speicher.konto_anlegen("Beispielpostfach", "peter@beispiel.example")
    inbox, rechn, gesendet = (speicher.ordner_id(konto, n) for n in ("INBOX", "Rechnungen", "Gesendet"))
    uid = 0
    for i in range(anzahl):
        uid += 1
        von = random.choice(ABSENDER)
        betreff, text = random.choice(THEMEN)
        tage = random.random() * (0.8 if i < 24 else 21)
        news = von[0].startswith(("Newsletter", "Codehaus"))
        roh = _mail(von, betreff, text + f"\n\n(Nr. {i})", tage, html=news, anhang=("Rechnung" in betreff or random.random() < 0.08),
                    tracker=news and random.random() < 0.7)
        ziel = rechn if "Rechnung" in betreff or "Mahnung" in betreff else inbox
        speicher.speichern(konto, ziel, uid, mailleser.lesen(roh), gelesen=tage > 0.5 and random.random() < 0.8)
    for i in range(30):
        uid += 1
        roh = _mail(("Peter Päffgen", "peter@beispiel.example"), "Re: " + random.choice(THEMEN)[0], "Danke, ich melde mich dazu.", random.random() * 14)
        speicher.speichern(konto, gesendet, uid, mailleser.lesen(roh), gelesen=True)
    speicher.fertig()
    return konto
