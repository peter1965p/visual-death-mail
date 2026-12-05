"""„Sie haben visuelle Todespost.“ – Ton bei neuer Post im Posteingang. Rechnungen und Absagen bleiben stumm."""
import re
import shutil
import subprocess
import time
from pathlib import Path

TON = Path(__file__).parent / "assets" / "todespost.wav"
ERNST = re.compile(r"rechnung|mahnung|invoice|zahlungserinnerung|absage|leider|nicht berücksichtigen|anderweitig entschieden", re.I)


def hoechste_id(db) -> int:
    return db.execute("select coalesce(max(id), 0) from nachrichten").fetchone()[0]


def anlass(db, nach_id: int, jetzt=None) -> bool:
    """Gibt es seit nach_id eine frische, ungelesene Mail im Posteingang, bei der man lachen darf?"""
    seit = int(jetzt or time.time()) - 86400  # nachgeladene alte Post zählt nicht
    zeilen = db.execute(
        "select n.betreff, substr(n.text, 1, 600) from nachrichten n join ordner o on o.id = n.ordner "
        "where n.id > ? and n.gelesen = 0 and n.datum >= ? and upper(o.name) = 'INBOX'", (nach_id, seit))
    return any(not ERNST.search(f"{betreff or ''} {text or ''}") for betreff, text in zeilen)


def spielen() -> None:
    for programm in ("pw-play", "paplay", "aplay"):
        if shutil.which(programm):
            subprocess.Popen([programm, str(TON)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
