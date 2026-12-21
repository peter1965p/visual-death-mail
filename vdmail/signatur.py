"""Signaturen pro Konto: Text einsetzen und beim Wechsel des Absenders austauschen. Reiner Text, abgetrennt mit „-- “ (RFC 3676)."""
TRENNER = "-- "
MAX_LAENGE = 2000


def sauber(text: str) -> str:
    """Eingabe aus dem Dialog: Zeilenenden vereinheitlichen, Leerzeichen am Zeilenende und Leerzeilen am Rand weg, begrenzen."""
    zeilen = [z.rstrip() for z in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join(zeilen).strip("\n")[:MAX_LAENGE]


def block(signatur: str) -> str:
    """Der Text, der in die Mail kommt (leer, wenn das Konto keine Signatur hat)."""
    s = sauber(signatur)
    return f"\n\n{TRENNER}\n{s}" if s else ""


def einsetzen(text: str, signatur: str) -> str:
    """Signatur oben, vor Zitat oder weitergeleiteter Mail: dort steht der Cursor und dort schreibt man. Entwürfe beginnen mit Leerzeilen."""
    return block(signatur) + text


def tauschen(text: str, alt: str, neu: str) -> tuple[str, bool]:
    """Ersetzt die (unveränderte) Signatur des bisherigen Absenders durch die des neuen. Wurde sie von Hand bearbeitet oder gelöscht,
    bleibt der Text, wie er ist; Rückgabe: (Text, ersetzt?)."""
    a, n = block(alt), block(neu)
    if a and a in text:
        return text.replace(a, n, 1), True
    return text, False
