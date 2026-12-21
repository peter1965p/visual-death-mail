"""Start: python3 -m vdmail [--tray] [mailto:… | datei.ics] [--demo] [--aufnahme datei.png [mail|suche|ki]]"""
import sys
from pathlib import Path

from . import aufruf, demo, oberflaeche
from .speicher import Speicher


def _fehler_melden(art, wert, spur):
    """Ein Fehler in einem Klick-Handler darf das Programm nicht beenden (PyQt bricht sonst mit abort() ab): ins Protokoll schreiben, weiterlaufen."""
    import time
    import traceback
    try:
        pfad = Path.home() / ".local/share/visual-death-mail" / "fehler.log"
        pfad.parent.mkdir(parents=True, exist_ok=True)
        with open(pfad, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + "".join(traceback.format_exception(art, wert, spur)) + "\n")
    except OSError:
        pass
    sys.__excepthook__(art, wert, spur)


def main(argv=None):
    sys.excepthook = _fehler_melden
    a = list(sys.argv[1:] if argv is None else argv)
    ist_demo = "--demo" in a
    aufnahme = None
    if "--aufnahme" in a:
        i = a.index("--aufnahme")
        aufnahme = (a[i + 1], a[i + 2] if len(a) > i + 2 and not a[i + 2].startswith("--") else "start")
    pfad = ":memory:" if (ist_demo and aufnahme) else str(Path.home() / ".local/share/visual-death-mail" / ("demo.db" if ist_demo else "mail.db"))
    s = Speicher(pfad, timeout=3, autocommit=True)   # die Oberfläche wartet nie lange auf den Abruf im Hintergrund
    if ist_demo and not s.konten():
        demo.fuellen(s)
    if pfad == ":memory:":  # Aufnahme: der KI-Thread öffnet eine eigene Verbindung, nimmt aber nichts aus dem Speicher
        pass
    return oberflaeche.starten(s, pfad, ist_demo, aufnahme, still="--tray" in a, ziele=[] if aufnahme else aufruf.ziele(a))


if __name__ == "__main__":
    sys.exit(main())
