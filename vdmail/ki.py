"""KI-Assistent: Tagesübersicht über das Claude-Code-Abo (Standard) oder lokal über Ollama. Nie über einen API-Schlüssel.
Ohne KI gibt es eine einfache Übersicht aus den Zahlen, damit die Seite nie leer bleibt."""
import json
import re
import subprocess
import time
from collections import Counter

MAX_ZEICHEN = 14000
WICHTIG = re.compile(r"(\?|frist|dringend|bitte|rechnung|mahnung|termin|zusage|einladung|angebot|deadline|heute|morgen)", re.I)


def aufgabe(mails) -> str:
    teile = []
    for m in mails:
        teile.append(f"- Von: {m['von']} | Betreff: {m['betreff']} | {'GELESEN' if m['gelesen'] else 'UNGELESEN'}\n  {(m['text'] or '')[:260].replace(chr(10), ' ')}")
    mails_text = "\n".join(teile)[:MAX_ZEICHEN]
    return ("Du bist der Assistent in einem Mail-Programm. Fasse den Posteingang auf Deutsch kurz zusammen. "
            "Format: Zuerst ein Satz zur Lage. Dann „Wichtig heute“ mit höchstens 5 Punkten (wer, was, bis wann), "
            "dann „Kann warten“ in einem Satz. Keine Anrede, keine Floskeln, nichts erfinden, nur das, was in den Mails steht.\n\n"
            "Mails:\n" + mails_text)


def einfache_uebersicht(mails) -> str:
    """Rechnet ohne KI: Zahlen, häufigste Absender, Mails mit Fragen oder Fristen."""
    if not mails:
        return "Heute ist nichts Neues eingegangen."
    ungelesen = [m for m in mails if not m["gelesen"]]
    top = Counter(m["von"] for m in mails).most_common(3)
    dringend = [m for m in ungelesen if WICHTIG.search(f"{m['betreff']} {(m['text'] or '')[:300]}")][:5]
    z = [f"{len(mails)} Mails, davon {len(ungelesen)} ungelesen. Häufigste Absender: " + ", ".join(f"{n} ({c})" for n, c in top) + "."]
    if dringend:
        z.append("Das sieht nach Handlungsbedarf aus:")
        z += [f"• {m['von']}: {m['betreff']}" for m in dringend]
    return "\n".join(z)


def claude_code(prompt: str, run=subprocess.run, zeit: int = 120) -> str:
    r = run(["claude", "-p", "--output-format", "text"], input=prompt, capture_output=True, text=True, timeout=zeit)
    if r.returncode or not r.stdout.strip():
        raise RuntimeError((r.stderr or "keine Antwort").strip()[:200])
    return r.stdout.strip()


def ollama(prompt: str, modell: str = "llama3.1", run=subprocess.run, zeit: int = 180) -> str:
    r = run(["ollama", "run", modell], input=prompt, capture_output=True, text=True, timeout=zeit)
    if r.returncode or not r.stdout.strip():
        raise RuntimeError((r.stderr or "keine Antwort").strip()[:200])
    return r.stdout.strip()


def tagesuebersicht(speicher, anbieter: str = "claude-code", seit_stunden: int = 24, fn=None) -> tuple[str, str]:
    """(Text, Quelle). Quelle: „Claude“, „Ollama“ oder „ohne KI“. Fällt bei Fehlern auf die einfache Übersicht zurück."""
    mails = speicher.heute(int(time.time()) - seit_stunden * 3600)
    if not mails:
        return "Heute ist nichts Neues eingegangen.", "ohne KI"
    try:
        if fn is not None:
            return fn(aufgabe(mails)), "KI"
        if anbieter == "ollama":
            return ollama(aufgabe(mails)), "Ollama"
        return claude_code(aufgabe(mails)), "Claude"
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        return einfache_uebersicht(mails) + f"\n\n(KI nicht erreichbar: {e})", "ohne KI"
