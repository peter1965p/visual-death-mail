"""Start: python3 -m vdmail [--tray] [mailto:… | datei.ics] [--demo] [--aufnahme datei.png [mail|suche|ki]]"""
import sys
from pathlib import Path

from . import aufruf, demo, oberflaeche
from .speicher import Speicher


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    ist_demo = "--demo" in a
    aufnahme = None
    if "--aufnahme" in a:
        i = a.index("--aufnahme")
        aufnahme = (a[i + 1], a[i + 2] if len(a) > i + 2 and not a[i + 2].startswith("--") else "start")
    pfad = ":memory:" if (ist_demo and aufnahme) else str(Path.home() / ".local/share/visual-death-mail" / ("demo.db" if ist_demo else "mail.db"))
    s = Speicher(pfad)
    if ist_demo and not s.konten():
        demo.fuellen(s)
    if pfad == ":memory:":  # Aufnahme: der KI-Thread öffnet eine eigene Verbindung, nimmt aber nichts aus dem Speicher
        pass
    return oberflaeche.starten(s, pfad, ist_demo, aufnahme, still="--tray" in a, ziele=[] if aufnahme else aufruf.ziele(a))


if __name__ == "__main__":
    sys.exit(main())
