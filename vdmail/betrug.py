"""Betrug und Phishing an der Machart erkennen, nicht an der Adresse (die wechselt ständig). Alles lokal, nichts verlässt den Rechner.

Merkmale geben Punkte; dazu lernt ein kleiner Bayes-Filter aus dem eigenen Spam-Ordner."""
import math
import re
from collections import Counter
from urllib.parse import urlsplit

WARNEN, VERSCHIEBEN = 4, 6       # ab diesen Punkten: Warnung bzw. (nur durch Merkmale, nie durch Bayes allein) in den Spam

MARKEN = {"paypal": "paypal", "amazon": "amazon", "sparkasse": "sparkasse", "volksbank": "volksbank", "commerzbank": "commerzbank",
          "postbank": "postbank", "dhl": "dhl", "telekom": "telekom", "netflix": "netflix", "apple": "apple", "microsoft": "microsoft",
          "ebay": "ebay", "klarna": "klarna", "finanzamt": "elster", "ionos": "ionos", "strato": "strato"}
PRIVATPOST = {"msn.com", "hotmail.com", "hotmail.de", "outlook.com", "outlook.de", "live.com", "live.de"}
LOCKEN = ("seelenverwandt", "dich kennenlernen", "kennen zu lernen", "hingezogen", "heißeste", "einsam", "ernsthafte beziehung", "mein profil",
          "mein foto", "mein lieber", "lotterie", "gewinner", "erbschaft", "millionen", "bitcoin", "krypto", "potenz")
DRUCK = ("konto gesperrt", "konto wurde gesperrt", "konto eingeschränkt", "verifizieren sie", "bestätigen sie ihre", "innerhalb von 24",
         "letzte mahnung", "zollgebühr", "paket konnte nicht zugestellt", "ungewöhnliche aktivität", "passwort läuft ab", "sofort handeln")
PLATZHALTER = re.compile(r"(?<![\w!])!(?:AGE|NAME|CITY|FNAME)\b|\{\{?\s*(?:name|vorname|age|city|email)\s*\}?\}|%(?:NAME|AGE|EMAIL|FIRSTNAME)%|\[(?:NAME|AGE|CITY)\]")
LINK = re.compile(r"\[([^\[\]\n]{1,200})\]\((https?://[^)\s]+)\)")
AN_FREMD = re.compile(r"(?:e-?mail|nachricht) (?:wird|wurde) an\s+\[?([\w.+-]+@[\w.-]+\.\w+)", re.I)


def _domain(url: str) -> str:
    try:
        h = (urlsplit(url if "//" in url else "//" + url).hostname or "").lower()
        h = h.encode("ascii").decode("idna") if "xn--" in h else h      # Umlaut-Domains in beiden Schreibweisen vergleichen
    except (ValueError, UnicodeError):
        return ""
    return ".".join(h.split(".")[-2:]) if not re.fullmatch(r"[\d.]+", h) else h


def merkmale(m, eigene: set[str]) -> list[tuple[int, str]]:
    """m: Zeile aus `nachrichten` (oder dict mit von, von_adresse, an, betreff, text, anhaenge)."""
    name, adresse = (m["von"] or "").strip(), (m["von_adresse"] or "").strip().lower()
    an, betreff, text = (m["an"] or "").lower(), m["betreff"] or "", (m["text"] or "")[:8000]
    alles = f"{betreff}\n{text}".lower()
    aus: list[tuple[int, str]] = []
    lokal, _, domain = adresse.partition("@")
    if lokal == "support" and domain in PRIVATPOST and not re.search(r"microsoft|msn|outlook|hotmail", name.lower()):
        aus.append((VERSCHIEBEN, f"„{name}“ schreibt von {adresse}: ein Privatpostfach, das sich als Support ausgibt"))
    marke = next((n for n, d in MARKEN.items() if re.search(rf"\b{n}\b", name.lower()) and d not in domain), None)
    if marke:
        aus.append((4, f"Gibt sich als „{marke}“ aus, schreibt aber von {domain or 'unbekannt'}"))
    elif re.fullmatch(r"[A-ZÄÖÜ][a-zäöü]{2,}", name) and adresse and name.lower()[:4] not in adresse:
        aus.append((2, f"Name „{name}“ passt nicht zur Adresse {adresse}"))
    if eigene and not any(e in an for e in eigene):
        aus.append((1 if an else 2, "Nicht an dich adressiert"))
    if PLATZHALTER.search(f"{betreff}\n{text}"):
        aus.append((4, "Kaputte Serienvorlage (Platzhalter nicht ersetzt)"))
    f = AN_FREMD.search(text)
    if f and eigene and f.group(1).lower() not in eigene:
        aus.append((3, f"Ging angeblich an {f.group(1)}, nicht an dich"))
    locken = [w for w in LOCKEN if w in alles]
    if len(locken) >= 2:
        aus.append((3, "Lockmuster: " + ", ".join(locken[:3])))
    links = LINK.findall(text)
    druck = [w for w in DRUCK if w in alles]
    if druck and ("http" in alles):
        aus.append((3, f"Macht Druck („{druck[0]}“) und will, dass du klickst"))
    for sichtbar, ziel in links:
        s = re.search(r"(?:https?://|www\.)([\w.-]+\.\w{2,})", sichtbar)
        if s and _domain(s.group(1)) != _domain(ziel):
            aus.append((3, f"Link zeigt {s.group(1)}, führt aber zu {_domain(ziel)}"))
            break
    hosts = [urlsplit(u).hostname or "" for u in re.findall(r"https?://[^\s)\]<>\"]+", text) if "[" not in u]
    if any(re.fullmatch(r"\d+\.\d+\.\d+\.\d+", h) for h in hosts):
        aus.append((3, "Link auf eine nackte IP-Adresse"))
    for a in (m["anhaenge"] or "").lower().split("\n"):
        if re.search(r"\.(exe|scr|js|vbs|bat|cmd|jar|iso|img|lnk|hta)$", a) or re.search(r"\.(pdf|docx?|jpe?g|png)\.\w{2,4}$", a):
            aus.append((5, f"Gefährlicher Anhang: {a[:60]}"))
            break
    return aus


def woerter(m) -> set[str]:
    return set(re.findall(r"[a-zäöüß]{3,20}", f"{m['von'] or ''} {m['von_adresse'] or ''} {m['betreff'] or ''} {(m['text'] or '')[:3000]}".lower()))


class Bayes:
    def __init__(self, spam, gut):
        self.s, self.g, self.ns, self.ng = Counter(), Counter(), 0, 0
        for m in spam:
            self.s.update(woerter(m)); self.ns += 1
        for m in gut:
            self.g.update(woerter(m)); self.ng += 1

    def wahrscheinlich(self, m) -> float:
        """Wie sehr ähnelt die Mail dem eigenen Spam (0…1)? Ohne genug Übungsmaterial 0,5."""
        if self.ns < 40 or self.ng < 40:
            return 0.5
        werte = []
        for w in woerter(m):
            a, b = self.s[w] / self.ns, self.g[w] / self.ng
            n = self.s[w] + self.g[w]
            if n >= 3:
                p = (0.5 + n * (a / (a + b))) / (1 + n)
                werte.append(min(0.99, max(0.01, p)))
        werte = sorted(werte, key=lambda p: -abs(p - 0.5))[:20]
        if not werte:
            return 0.5
        x = sum(math.log(1 - p) - math.log(p) for p in werte)
        return 1 / (1 + math.exp(max(-500, min(500, x))))


def lernen(db) -> Bayes:
    spalten = "n.von, n.von_adresse, n.betreff, n.text"
    spam = "(lower(o.name) like '%spam%' or lower(o.name) like '%junk%')"
    return Bayes(db.execute(f"select {spalten} from nachrichten n join ordner o on o.id=n.ordner where {spam} order by n.datum desc limit 3000"),
                 db.execute(f"select {spalten} from nachrichten n join ordner o on o.id=n.ordner where not {spam} and n.gelesen=1 order by n.datum desc limit 3000"))


def eigene_adressen(db) -> set[str]:
    return {r[0].strip().lower() for r in db.execute("select adresse from konten") if r[0]}


def bekannt(db, adresse: str) -> bool:
    """Vertraut, oder du hast selbst schon dorthin geschrieben: solche Mails werden nie verschoben."""
    a = (adresse or "").strip().lower()
    if not a:
        return False
    if db.execute("select 1 from nachrichten n join ordner o on o.id=n.ordner where (lower(o.name) like '%sent%' or lower(o.name) like '%gesendet%') "
                  "and instr(lower(n.an), ?) > 0 limit 1", (a,)).fetchone():
        return True
    return False


def urteil(m, eigene: set[str], bayes: Bayes | None = None) -> tuple[int, int, list[str]]:
    """(Punkte gesamt, Punkte nur aus Merkmalen, Gründe)."""
    mm = merkmale(m, eigene)
    fest = sum(p for p, _ in mm)
    gruende = [g for _, g in mm]
    gesamt = fest
    if bayes and fest and bayes.wahrscheinlich(m) > 0.95:
        gesamt += 3
        gruende.append("Ähnelt stark den Mails in deinem Spam-Ordner")
    return gesamt, fest, gruende


REGELSTAND = 2      # hochzählen, wenn die Merkmale schärfer werden: dann wird der Posteingang einmal ganz neu durchgesehen


def aussortieren(imap, speicher, konto: int, ordner_name: str, ordner: int, ab_uid: int, verschieben) -> int:
    """Mails mit eindeutigen Merkmalen auf dem Server in den Spam-Ordner schieben (dort wiederherstellbar).
    Beim ersten Mal (je Regelstand) den ganzen Ordner, danach nur Neues. Bekannte und Vertraute bleiben unangetastet."""
    ziel = speicher.ziel_ordner(konto, "spam")
    if not ziel or ziel[0] == ordner_name:
        return 0
    db = speicher.db
    db.execute("create table if not exists betrug_stand(ordner integer primary key, regelstand integer)")
    stand = db.execute("select regelstand from betrug_stand where ordner=?", (ordner,)).fetchone()
    if not stand or stand[0] != REGELSTAND:
        ab_uid = 0
    eigene = eigene_adressen(db)
    treffer = [(m["id"], m["uid"], m["von_adresse"]) for m in db.execute("select * from nachrichten where ordner=? and uid>?", (ordner, ab_uid))
               if urteil(m, eigene)[1] >= VERSCHIEBEN]
    weg, offen = 0, False
    for nid, uid, adresse in treffer:
        if speicher.ist_vertraut(adresse) or bekannt(db, adresse):
            continue
        try:
            verschieben(imap, ordner_name, uid, ziel[0])
        except Exception:  # noqa: BLE001 – eine widerspenstige Mail hält die anderen nicht auf
            offen = True
            continue
        speicher.nachricht_entfernen(nid)
        speicher.fertig()
        weg += 1
    if not offen:      # sonst beim nächsten Abruf noch einmal ganz durchsehen
        db.execute("insert or replace into betrug_stand(ordner, regelstand) values (?,?)", (ordner, REGELSTAND))
    speicher.fertig()
    return weg
