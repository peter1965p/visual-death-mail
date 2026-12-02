"""Kennwörter gehören in den Schlüsselbund des Systems (Secret Service: KWallet, GNOME-Schlüsselbund), nie in eine Datei."""
import subprocess

DIENST = "visual-death-mail"


class SchluesselFehler(RuntimeError):
    pass


def _lauf(args, eingabe=None, run=subprocess.run):
    try:
        return run(["secret-tool", *args], input=eingabe, capture_output=True, text=True, timeout=20)
    except FileNotFoundError as e:
        raise SchluesselFehler("secret-tool fehlt (Paket libsecret): ohne Schlüsselbund speichert das Programm kein Kennwort.") from e


def speichern(adresse: str, kennwort: str, run=subprocess.run):
    r = _lauf(["store", "--label", f"Visual Death Mail: {adresse}", "dienst", DIENST, "konto", adresse], kennwort, run)
    if r.returncode:
        raise SchluesselFehler("Der Schlüsselbund hat das Kennwort nicht angenommen (ist er entsperrt?).")


def holen(adresse: str, run=subprocess.run) -> str | None:
    r = _lauf(["lookup", "dienst", DIENST, "konto", adresse], None, run)
    return r.stdout if r.returncode == 0 and r.stdout else None


def loeschen(adresse: str, run=subprocess.run):
    _lauf(["clear", "dienst", DIENST, "konto", adresse], None, run)
