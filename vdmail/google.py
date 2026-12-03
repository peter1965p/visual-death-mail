"""Anmeldung mit Google (OAuth 2.0 mit PKCE, Desktop-Ablauf): der Browser öffnet die Google-Seite, die Antwort kommt an eine
Adresse auf 127.0.0.1 zurück. Das Programm sieht nie dein Google-Kennwort. Es bekommt ein Erneuerungs-Token (kommt in den
Schlüsselbund) und holt sich damit kurzlebige Zugriffs-Token für IMAP und SMTP (XOAUTH2)."""
import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://mail.google.com/ openid email"
CLIENT_SCHLUESSEL = "client:google"


class GoogleFehler(RuntimeError):
    pass


def _b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def pkce_paar() -> tuple[str, str]:
    """(Verifier, Challenge) nach RFC 7636, Methode S256."""
    verifier = _b64url(secrets.token_bytes(48))
    return verifier, _b64url(hashlib.sha256(verifier.encode()).digest())


def auth_url(client_id: str, rueckkehr: str, challenge: str, state: str, mail: str = "", zusatz: str = "") -> str:
    q = {"client_id": client_id, "redirect_uri": rueckkehr, "response_type": "code", "scope": (SCOPE + " " + zusatz).strip(), "state": state,
         "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"}
    if mail:
        q["login_hint"] = mail
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


class _Empfaenger(HTTPServer):
    ergebnis: dict | None = None


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path != "/":
            self.send_response(404)
            self.end_headers()
            return
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        self.server.ergebnis = q
        seite = ("<html><meta charset=utf-8><body style='font-family:sans-serif;background:#1a1c22;color:#e7e8ec;text-align:center;padding-top:15vh'>"
                 "<h2 style='color:#5aa0e6'>Visual Death <span style='color:#f5a623'>Mail</span></h2>"
                 + ("<p>Das hat nicht geklappt. Du kannst dieses Fenster schließen und es im Programm noch einmal versuchen.</p>" if "error" in q or "code" not in q
                    else "<p>Angemeldet. Du kannst dieses Fenster schließen.</p>") + "</body></html>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(seite)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(seite)


def _post(url: str, daten: dict) -> dict:
    anfrage = urllib.request.Request(url, data=urllib.parse.urlencode(daten).encode(),
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(anfrage, timeout=30) as a:
            return json.load(a)
    except urllib.error.HTTPError as e:
        try:
            d = json.load(e)
            raise GoogleFehler(d.get("error_description") or d.get("error") or f"HTTP {e.code}") from e
        except ValueError:
            raise GoogleFehler(f"Google antwortet mit HTTP {e.code}") from e
    except OSError as e:
        raise GoogleFehler(f"Keine Verbindung zu Google: {e}") from e


def id_token_mail(id_token: str) -> str:
    """Die Adresse steht im mittleren Teil des Tokens. Er kommt direkt per TLS von Google, deshalb braucht es hier keine Signaturprüfung."""
    try:
        teil = id_token.split(".")[1]
        daten = json.loads(base64.urlsafe_b64decode(teil + "=" * (-len(teil) % 4)))
        return str(daten.get("email", ""))
    except (IndexError, ValueError):
        return ""


def anmelden(client_id: str, client_secret: str, mail: str = "", oeffnen=webbrowser.open, post=_post, zeit: int = 180,
             melden=lambda t: None, zusatz: str = "") -> dict:
    """Ganze Anmeldung: Browser öffnen, auf die Rückkehr warten, Code gegen Token tauschen.
    Gibt {"mail", "refresh_token", "access_token", "ablauf"} zurück."""
    verifier, challenge = pkce_paar()
    state = secrets.token_urlsafe(24)
    server = _Empfaenger(("127.0.0.1", 0), _Handler)
    rueckkehr = f"http://127.0.0.1:{server.server_address[1]}"
    server.timeout = 1
    melden("Der Browser öffnet die Google-Anmeldung …")
    try:
        oeffnen(auth_url(client_id, rueckkehr, challenge, state, mail, zusatz))
        ende = time.monotonic() + zeit
        while server.ergebnis is None and time.monotonic() < ende:
            server.handle_request()
    finally:
        server.server_close()
    q = server.ergebnis
    if q is None:
        raise GoogleFehler("Die Anmeldung hat zu lange gedauert.")
    if "error" in q:
        raise GoogleFehler("Google hat die Anmeldung abgelehnt (" + q["error"] + ").")
    if not secrets.compare_digest(q.get("state", ""), state):
        raise GoogleFehler("Die Antwort gehört nicht zu dieser Anmeldung (falscher Zustand); abgebrochen.")
    if "code" not in q:
        raise GoogleFehler("Google hat keinen Code geschickt.")
    melden("Anmeldung wird abgeschlossen …")
    t = post(TOKEN_URL, {"code": q["code"], "client_id": client_id, "client_secret": client_secret, "code_verifier": verifier,
                         "redirect_uri": rueckkehr, "grant_type": "authorization_code"})
    if t.get("scope") and "https://mail.google.com/" not in t["scope"].split():
        raise GoogleFehler("Der Gmail-Zugriff wurde nicht erlaubt. Bitte noch einmal anmelden und auf der Zustimmungsseite das Häkchen "
                           "beim Lesen und Senden von Mails setzen.")
    if zusatz and t.get("scope") and not set(zusatz.split()) <= set(t["scope"].split()):
        raise GoogleFehler("Der Kalender-Zugriff wurde nicht erlaubt. Bitte noch einmal anmelden und alle Häkchen setzen.")
    if not t.get("refresh_token"):
        raise GoogleFehler("Google hat kein Erneuerungs-Token geschickt (vielleicht war die App schon freigegeben: Zugriff unter "
                           "myaccount.google.com/permissions entziehen und noch einmal versuchen).")
    return {"mail": id_token_mail(t.get("id_token", "")), "refresh_token": t["refresh_token"], "access_token": t.get("access_token", ""),
            "ablauf": time.time() + int(t.get("expires_in", 3600))}


def erneuern(client_id: str, client_secret: str, refresh_token: str, post=_post, jetzt=time.time) -> tuple[str, float]:
    t = post(TOKEN_URL, {"client_id": client_id, "client_secret": client_secret, "refresh_token": refresh_token, "grant_type": "refresh_token"})
    if not t.get("access_token"):
        raise GoogleFehler("Google hat kein Zugriffs-Token geschickt.")
    return t["access_token"], jetzt() + int(t.get("expires_in", 3600))


def xoauth2(benutzer: str, token: str) -> str:
    return f"user={benutzer}\x01auth=Bearer {token}\x01\x01"


_zwischen: dict[str, tuple[str, float]] = {}


def zugriff(adresse: str, holen, post=_post, jetzt=time.time) -> str:
    """Gültiges Zugriffs-Token für ein Google-Konto; holt ein neues, wenn das alte fast abgelaufen ist.
    `holen(name)` liefert Geheimnisse aus dem Schlüsselbund."""
    t = _zwischen.get(adresse)
    if t and t[1] - 60 > jetzt():
        return t[0]
    client = holen(CLIENT_SCHLUESSEL)
    refresh = holen("google:" + adresse)
    if not client or not refresh:
        raise GoogleFehler("Der Google-Zugang fehlt im Schlüsselbund. Bitte das Konto neu verbinden.")
    c = json.loads(client)
    token, ablauf = erneuern(c["id"], c["secret"], refresh.strip(), post, jetzt)
    _zwischen[adresse] = (token, ablauf)
    return token


def client_aus_json(pfad) -> dict:
    """Liest die von Google heruntergeladene Client-Datei; nur Clients vom Typ „Desktop-App“ passen."""
    try:
        d = json.loads(open(pfad, encoding="utf-8").read())
        c = d["installed"]
        return {"id": c["client_id"], "secret": c["client_secret"]}
    except KeyError as e:
        raise GoogleFehler("Das ist keine Client-Datei vom Typ „Desktop-App“.") from e
    except (OSError, ValueError, TypeError) as e:
        raise GoogleFehler("Die Datei ließ sich nicht lesen.") from e
