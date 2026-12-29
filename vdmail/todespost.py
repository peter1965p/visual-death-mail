"""„Sie haben visuelle Todespost.“ – Ton bei neuer Post im Posteingang. Rechnungen und Absagen bleiben stumm, im Zweifel ertönt er."""
import re
import shutil
import subprocess
import time
from pathlib import Path

TON = Path(__file__).parent / "assets" / "todespost.wav"
# Im Zweifel laut: lieber zehn Absagen mit Ton als eine Einladung stumm.
# LAUT gewinnt immer und wird im ganzen Text gesucht.
LAUT = re.compile(r"einladung|gespräch|interview|termin|zusage|angebot|vertrag", re.I)
# STUMM wird nur in Betreff und Textanfang gesucht. „Stromrechnung“ zählt, „Abrechnung“ und „Berechnung“ nicht.
STUMM = re.compile(r"(?<!ab)(?<!be)rechnung|mahnung|invoice|zahlungserinnerung|absage|leider müssen wir|leider keine|"
                   r"andere[nr]? bewerb|andere[nr]? person|anderweitig entschieden|bedauer|nicht (?:weiter )?berücksichtigen", re.I)


def grund(betreff: str, text: str) -> str | None:
    """Das Wort oder die Wendung, deretwegen eine Mail stumm bleibt; None heißt: Ton."""
    betreff, text = betreff or "", " ".join((text or "").split())  # Zeilenumbrüche zerreißen keine Wendung
    if LAUT.search(f"{betreff} {text}"):
        return None
    treffer = STUMM.search(f"{betreff} {text[:600]}")
    return treffer.group(0) if treffer else None


def stumm(betreff: str, text: str) -> bool:
    return grund(betreff, text) is not None


def hoechste_id(db) -> int:
    return db.execute("select coalesce(max(id), 0) from nachrichten").fetchone()[0]


def anlass(db, nach_id: int, jetzt=None) -> bool:
    """Gibt es seit nach_id eine frische, ungelesene Mail im Posteingang, bei der man lachen darf?"""
    seit = int(jetzt or time.time()) - 86400  # nachgeladene alte Post zählt nicht
    zeilen = db.execute(
        "select n.betreff, n.text from nachrichten n join ordner o on o.id = n.ordner "
        "where n.id > ? and n.gelesen = 0 and n.datum >= ? and upper(o.name) = 'INBOX'", (nach_id, seit))
    return any(not stumm(betreff, text) for betreff, text in zeilen)


def ton_datei(eigener: str = "") -> Path:
    """Der selbst gewählte Ton, solange die Datei noch da ist; sonst der mitgelieferte."""
    return Path(eigener) if eigener and Path(eigener).is_file() else TON


def spielen(eigener: str = "") -> None:
    for programm in ("pw-play", "paplay", "aplay"):
        if shutil.which(programm):
            subprocess.Popen([programm, str(ton_datei(eigener))], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
