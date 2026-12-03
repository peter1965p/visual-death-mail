"""Was beim Start übergeben wird: mailto:-Links und Kalenderdateien (.ics)."""
from pathlib import Path
from urllib.parse import unquote, urlsplit


def mailto(adresse: str) -> dict:
    """mailto: zerlegen. Anhänge und Blindkopie werden nie aus einem Link übernommen."""
    t = urlsplit(adresse)
    felder = {}
    for paar in t.query.split("&"):
        name, _, wert = paar.partition("=")
        felder[name.lower()] = unquote(wert)  # unquote statt parse_qs: „+" bleibt ein Plus
    eine_zeile = lambda s: " ".join(s.split())
    an = ", ".join(x for x in (eine_zeile(unquote(t.path)), eine_zeile(felder.get("to", "")), eine_zeile(felder.get("cc", ""))) if x)
    return {"an": an, "betreff": eine_zeile(felder.get("subject", "")), "text": felder.get("body", "").replace("\r\n", "\n")}


def ziele(argumente) -> list[str]:
    """Nur mailto:-Links und vorhandene .ics-Dateien, Dateien als vollständiger Pfad."""
    aus = []
    for a in argumente:
        if a.lower().startswith("mailto:"):
            aus.append(a)
        elif not a.startswith("--"):
            p = Path(unquote(urlsplit(a).path) if a.startswith("file:") else a)
            if p.suffix.lower() == ".ics" and p.is_file():
                aus.append(str(p.resolve()))
    return aus
