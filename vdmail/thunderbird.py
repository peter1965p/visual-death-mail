"""Konten aus Thunderbird übernehmen: Einstellungen aus prefs.js, gespeicherte Kennwörter lokal über die NSS-Bibliothek (nur, wenn
kein Hauptkennwort gesetzt ist). Der Google-Zugang (OAuth) von Thunderbird gehört Thunderbird und wird bewusst NICHT benutzt:
Google-Konten werden nur als Konto vorgemerkt und über die eigene Anmeldung verbunden."""
import base64
import configparser
import ctypes
import json
import re
import shutil
import tempfile
from pathlib import Path

GMAIL = {"imap.gmail.com", "imap.googlemail.com"}


class ThunderbirdFehler(RuntimeError):
    pass


def profile(home: Path | None = None) -> list[Path]:
    """Thunderbird-Profile, das als Standard markierte zuerst."""
    home = home or Path.home()
    basen = [home / ".thunderbird", home / ".var/app/org.mozilla.Thunderbird/.thunderbird", home / "snap/thunderbird/common/.thunderbird"]
    funde: list[Path] = []
    for b in basen:
        ini = b / "profiles.ini"
        if ini.is_file():
            c = configparser.RawConfigParser()
            try:
                c.read(ini, encoding="utf-8")
            except configparser.Error:
                continue
            for sek in c.sections():
                if sek.startswith("Profile") and c.has_option(sek, "Path"):
                    p = (b / c.get(sek, "Path")) if c.get(sek, "IsRelative", fallback="1") == "1" else Path(c.get(sek, "Path"))
                    if (p / "prefs.js").is_file():
                        if c.get(sek, "Default", fallback="0") == "1":
                            funde.insert(0, p)
                        else:
                            funde.append(p)
        if b.is_dir():
            funde += [p for p in sorted(b.glob("*.default*")) if (p / "prefs.js").is_file() and p not in funde]
    return list(dict.fromkeys(funde))


ZEILE = re.compile(r'^user_pref\("([^"]+)",\s*(.+)\);\s*$')


def prefs_lesen(pfad: Path) -> dict:
    p = {}
    for z in Path(pfad).read_text(encoding="utf-8", errors="replace").splitlines():
        m = ZEILE.match(z)
        if not m:
            continue
        w = m.group(2).strip()
        if w.startswith('"'):
            try:
                w = json.loads(w)
            except ValueError:
                w = w[1:-1]
        elif w in ("true", "false"):
            w = w == "true"
        else:
            try:
                w = int(w)
            except ValueError:
                pass
        p[m.group(1)] = w
    return p


def signaturen_lesen(p: dict) -> dict[str, dict]:
    """Signaturen aller Absender-Identitäten: {adresse (klein): {"name", "html"?, "text"?}}. Aus prefs.js (htmlSigText); Signaturen aus Dateien bleiben außen vor."""
    aus = {}
    for schluessel, wert in p.items():
        m = re.fullmatch(r"mail\.identity\.(id\d+)\.htmlSigText", schluessel)
        if not m or not str(wert).strip():
            continue
        i = f"mail.identity.{m.group(1)}."
        adresse = str(p.get(i + "useremail", "")).strip().lower()
        if not adresse:
            continue
        art = "html" if p.get(i + "htmlSigFormat") else "text"
        aus[adresse] = {"name": str(p.get(i + "fullName", "")) or adresse, art: str(wert)}
    return aus


def signaturen_aller_profile(home: Path | None = None) -> dict[str, dict]:
    """Signaturen aus allen Thunderbird-Profilen (das Standardprofil gewinnt bei gleicher Adresse)."""
    ergebnis: dict[str, dict] = {}
    for profil in reversed(profile(home)):
        try:
            ergebnis.update(signaturen_lesen(prefs_lesen(profil / "prefs.js")))
        except OSError:
            continue
    return ergebnis


def _sicherung(art: int) -> str:
    return {0: "keine", 1: "starttls", 2: "ssl", 3: "ssl"}.get(art, "keine")


def konten_lesen(p: dict) -> list[dict]:
    """IMAP-Konten mit Server, Ports, Verschlüsselung und Art (imap, google oder oauth). POP3 und Newsgroups bleiben außen vor."""
    ergebnis = []
    for acc in str(p.get("mail.accountmanager.accounts", "")).split(","):
        acc = acc.strip()
        server = p.get(f"mail.account.{acc}.server")
        if not server or p.get(f"mail.server.{server}.type") != "imap":
            continue
        s = f"mail.server.{server}."
        ident = str(p.get(f"mail.account.{acc}.identities", "")).split(",")[0].strip()
        i = f"mail.identity.{ident}."
        host, benutzer = str(p.get(s + "hostname", "")), str(p.get(s + "userName", ""))
        if not host or not benutzer:
            continue
        sock = int(p.get(s + "socketType", 0) or 0)
        smtp_id = p.get(i + "smtpServer") or p.get("mail.smtp.defaultserver", "")
        m = f"mail.smtpserver.{smtp_id}."
        try_ssl = int(p.get(m + "try_ssl", 3) or 0)
        oauth = int(p.get(s + "authMethod", 0) or 0) == 10
        adresse = str(p.get(i + "useremail", "")) or (benutzer if "@" in benutzer else "")
        ergebnis.append({
            "name": str(p.get(i + "fullName", "")) or adresse, "bezeichnung": str(p.get(s + "name", "")) or adresse, "adresse": adresse,
            "benutzer": benutzer, "imap_server": host, "imap_port": int(p.get(s + "port", 993 if sock == 2 else 143)),
            "imap_sicherung": _sicherung(sock), "smtp_server": str(p.get(m + "hostname", "")),
            "smtp_port": int(p.get(m + "port", 465 if try_ssl == 3 else 587)), "smtp_sicherung": _sicherung(try_ssl),
            "smtp_benutzer": str(p.get(m + "username", "")) or benutzer,
            "art": ("google" if host in GMAIL else "oauth") if oauth else "imap",
        })
    return ergebnis


def passwoerter_aus_logins(logins: dict, entschluesseln) -> dict:
    """{(Protokoll, Host, Benutzer): Kennwort} für imap:// und smtp://. `entschluesseln(bytes) -> bytes` kapselt NSS."""
    erg = {}
    for l in logins.get("logins", []):
        m = re.match(r"^(imap|smtp)://(.+)$", l.get("hostname", ""))
        if not m:
            continue
        try:
            benutzer = entschluesseln(base64.b64decode(l["encryptedUsername"], validate=True)).decode("utf-8", "replace")
            kennwort = entschluesseln(base64.b64decode(l["encryptedPassword"], validate=True)).decode("utf-8", "replace")
        except (ValueError, KeyError, ThunderbirdFehler):
            continue
        if not benutzer or not kennwort:
            continue
        erg[(m.group(1), m.group(2), benutzer)] = kennwort
    return erg


class _Item(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint), ("data", ctypes.c_void_p), ("len", ctypes.c_uint)]


def kennwoerter_lesen(profil: Path) -> dict:
    """Entschlüsselt die in Thunderbird gespeicherten Mail-Kennwörter auf einer KOPIE von key4.db und logins.json
    (das Original bleibt unberührt, auch wenn Thunderbird läuft). Mit Hauptkennwort geht das nicht."""
    profil = Path(profil)
    if not (profil / "logins.json").is_file() or not (profil / "key4.db").is_file():
        return {}
    try:
        nss = ctypes.CDLL("libnss3.so")
    except OSError as e:
        raise ThunderbirdFehler("Die NSS-Bibliothek (libnss3) fehlt; die Kennwörter müssen einmal neu eingegeben werden.") from e
    with tempfile.TemporaryDirectory(prefix="vdmail-tb-") as tmp:
        Path(tmp).chmod(0o700)
        for n in ("key4.db", "logins.json", "cert9.db", "pkcs11.txt"):
            if (profil / n).is_file():
                shutil.copy2(profil / n, tmp)
        nss.NSS_Init.argtypes, nss.NSS_Init.restype = [ctypes.c_char_p], ctypes.c_int
        if nss.NSS_Init(("sql:" + tmp).encode()) != 0:
            raise ThunderbirdFehler("Der Schlüsselspeicher von Thunderbird ließ sich nicht öffnen.")
        try:
            nss.PK11_GetInternalKeySlot.restype = ctypes.c_void_p
            nss.PK11_CheckUserPassword.argtypes, nss.PK11_CheckUserPassword.restype = [ctypes.c_void_p, ctypes.c_char_p], ctypes.c_int
            slot = nss.PK11_GetInternalKeySlot()
            if nss.PK11_CheckUserPassword(slot, b"") != 0:
                raise ThunderbirdFehler("Thunderbird ist mit einem Hauptkennwort geschützt; die Kennwörter werden nicht übernommen.")
            nss.PK11SDR_Decrypt.argtypes = [ctypes.POINTER(_Item), ctypes.POINTER(_Item), ctypes.c_void_p]
            nss.PK11SDR_Decrypt.restype = ctypes.c_int

            def entschluesseln(roh: bytes) -> bytes:
                puffer = ctypes.create_string_buffer(roh, len(roh))
                ein, aus = _Item(0, ctypes.cast(puffer, ctypes.c_void_p), len(roh)), _Item()
                if nss.PK11SDR_Decrypt(ctypes.byref(ein), ctypes.byref(aus), None) != 0:
                    raise ThunderbirdFehler("Entschlüsselung fehlgeschlagen")
                try:
                    return ctypes.string_at(aus.data, aus.len)
                finally:
                    nss.SECITEM_ZfreeItem.argtypes = [ctypes.POINTER(_Item), ctypes.c_int]
                    nss.SECITEM_ZfreeItem(ctypes.byref(aus), 0)
            return passwoerter_aus_logins(json.loads((Path(tmp) / "logins.json").read_text()), entschluesseln)
        finally:
            nss.NSS_Shutdown()
