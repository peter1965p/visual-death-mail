"""Termineinladungen aus Mails (iCalendar): lesen, in den Kalender eintragen, Antwort an den Einladenden bauen (iTIP REPLY)."""
import re
from datetime import datetime, timezone
from email.message import EmailMessage

from . import abruf, kalender

ANTWORTEN = {"ACCEPTED": "Zugesagt", "TENTATIVE": "Vielleicht", "DECLINED": "Abgesagt"}


def lesen(text: str) -> dict | None:
    """Erster Termin der Einladung samt Art (REQUEST, CANCEL, PUBLISH) und Einladendem."""
    termine = kalender.ics_lesen(text)
    if not termine:
        return None
    zeilen = re.sub(r"\r?\n[ \t]", "", text).splitlines()
    methode = next((z.split(":", 1)[1].strip().upper() for z in zeilen if z.startswith("METHOD:")), "PUBLISH")
    block = zeilen[zeilen.index("BEGIN:VEVENT") + 1:zeilen.index("END:VEVENT")]
    roh = [z for z in block if re.match(r"(UID|DTSTART|DTEND|SEQUENCE|RECURRENCE-ID|SUMMARY|ORGANIZER)[;:]", z)]
    organisator = next((m[1] for z in roh if z.startswith("ORGANIZER") and (m := re.search(r"mailto:([^\s;,>\"]+@[^\s;,>\"]+)\s*$", z, re.I))), "")
    return {"termin": termine[0], "methode": methode, "organisator": organisator, "roh": roh}


def vorhanden(db, t: dict):
    return db.execute("select * from termine where (uid is not null and uid=?) or (titel=? and beginn=?)",
                      ("ics:" + t.get("uid", ""), t["titel"], t["beginn"])).fetchone()


def eintragen(termine, e: dict, gkal: str | None, mail: int | None = None, vorlaeufig: bool = False) -> bool:
    """Trägt den Termin ein, falls er noch nicht im Kalender steht. True = neu eingetragen."""
    t = e["termin"]
    if vorhanden(termine.db, t):
        return False
    termine.speichern({"titel": t["titel"], "beginn": t["beginn"], "ende": t["ende"], "ganztag": int(bool(t.get("ganztag"))),
                       "ort": t.get("ort", ""), "notiz": (("Vorläufig zugesagt\n" if vorlaeufig else "") + t.get("notiz", "")).strip(),
                       "erinnern": 0 if t.get("ganztag") else 15, "uid": "ics:" + t.get("uid", f"{t['titel']}{t['beginn']}"),
                       "mail": mail, "gkal": gkal})
    return True


def antwort(e: dict, eigene: str, status: str) -> EmailMessage:
    """Antwort-Mail an den Einladenden, die dessen Kalender automatisch versteht."""
    titel = e["termin"]["titel"].replace("\r", " ").replace("\n", " ")
    wort = ANTWORTEN[status]
    ics = "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Visual Death//Mail//DE", "METHOD:REPLY", "BEGIN:VEVENT",
                       *e["roh"], f"DTSTAMP:{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}",
                       f"ATTENDEE;PARTSTAT={status}:mailto:{eigene}", "END:VEVENT", "END:VCALENDAR", ""])
    m = abruf.nachricht_bauen(eigene, e["organisator"], f"{wort}: {titel}", f"{wort}: {titel}\n\n{eigene}")
    m.add_alternative(ics, subtype="calendar", params={"method": "REPLY"})
    return m
