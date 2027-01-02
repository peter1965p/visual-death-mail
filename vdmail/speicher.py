"""Lokaler Speicher: SQLite mit Volltextsuche (FTS5). Alle Mails liegen auf dem Rechner, die Suche braucht kein Netz."""
import re
import sqlite3
import threading
import time
from pathlib import Path

from .adressbuch import Adressbuch
from .kalender import Planer, Termine

SCHEMA = """
create table if not exists konten (id integer primary key, name text not null, adresse text not null unique, art text not null default 'imap');
create table if not exists ordner (id integer primary key, konto integer not null references konten(id) on delete cascade,
    name text not null, unique(konto, name));
create table if not exists nachrichten (
    id integer primary key, konto integer not null, ordner integer not null references ordner(id) on delete cascade,
    uid integer not null, msgid text, von text, von_adresse text, an text, betreff text, datum integer,
    gelesen integer not null default 0, markiert integer not null default 0, text text, anhaenge text default '',
    tracker integer not null default 0, hat_html integer, unique(ordner, uid));
create index if not exists nachrichten_datum on nachrichten(ordner, datum desc);
create table if not exists vertraut (adresse text primary key);
create virtual table if not exists suche using fts5(betreff, von, text, content='nachrichten', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2');
create trigger if not exists n_neu after insert on nachrichten begin
    insert into suche(rowid, betreff, von, text) values (new.id, new.betreff, new.von, new.text); end;
create trigger if not exists n_weg after delete on nachrichten begin
    insert into suche(suche, rowid, betreff, von, text) values ('delete', old.id, old.betreff, old.von, old.text); end;
"""


def suchausdruck(eingabe: str) -> str:
    """Macht aus Tipperei einen sicheren FTS5-Ausdruck: jedes Wort wird zur Vorsilbensuche, Sonderzeichen fallen weg."""
    worte = re.findall(r"[\w@.-]+", eingabe, flags=re.UNICODE)
    return " ".join('"' + w.replace('"', "") + '"*' for w in worte if w.strip(".-"))


_eigene = threading.local()   # Verbindungen, die der aktuelle Thread geöffnet hat


def schliessen_eigene() -> None:
    """Rollt alle Verbindungen des aktuellen Threads zurück und schließt sie. Am Ende jedes Hintergrund-Threads aufrufen:
    Python hält die Verbindung sonst in einem Zwischenspeicher am Leben (mitsamt offener Transaktion und Schreibsperre),
    bis die Speicherbereinigung sie irgendwann abräumt."""
    for s in getattr(_eigene, "liste", []):
        s.schliessen()
    _eigene.liste = []


class Speicher:
    def __init__(self, pfad="vdmail.db", timeout=30, autocommit=False):
        """`timeout`: wie lange auf eine gesperrte Datenbank gewartet wird. Hintergrund-Threads dürfen lange warten,
        die Oberfläche nicht (sonst friert sie ein). `autocommit`: jede Anweisung gilt sofort (die Oberfläche braucht keine
        langen Transaktionen und darf nie eine offen lassen)."""
        if pfad != ":memory:":
            Path(pfad).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(pfad), check_same_thread=False, timeout=timeout, **({"isolation_level": None} if autocommit else {}))
        if not hasattr(_eigene, "liste"):
            _eigene.liste = []
        _eigene.liste.append(self)
        self.db.row_factory = sqlite3.Row
        self.db.execute("pragma foreign_keys = on")
        self.db.execute("pragma journal_mode = wal")
        self.db.executescript(SCHEMA)
        spalten = {r[1] for r in self.db.execute("pragma table_info(konten)")}
        for sp, typ in (("benutzer", "text"), ("imap_server", "text"), ("imap_port", "integer default 993"),
                        ("smtp_server", "text"), ("smtp_port", "integer default 465")):
            if sp not in spalten:  # ältere Datenbanken nachrüsten
                self.db.execute(f"alter table konten add column {sp} {typ}")
        for sp in ("gemeinsam", "ki"):  # Schalter pro Konto
            if sp not in spalten:
                self.db.execute(f"alter table konten add column {sp} integer not null default 1")
        if "signatur" not in spalten:  # Signatur je Konto (reiner Text)
            self.db.execute("alter table konten add column signatur text not null default ''")
        if "signatur_html" not in spalten:  # Signatur mit Logo, Farben und Links (bereinigtes HTML)
            self.db.execute("alter table konten add column signatur_html text not null default ''")
        if "kalender" not in spalten:
            self.db.execute("alter table konten add column kalender integer not null default 0")
        if "hat_html" not in {r[1] for r in self.db.execute("pragma table_info(nachrichten)")}:   # NULL = noch unbekannt, 0 = nur Text, 1 = HTML
            self.db.execute("alter table nachrichten add column hat_html integer")
        if "tief" not in {r[1] for r in self.db.execute("pragma table_info(ordner)")}:
            self.db.execute("alter table ordner add column tief integer")
        self.adressbuch = Adressbuch(self.db)
        self.termine = Termine(self.db)
        self.planer = Planer(self.db)
        self.db.commit()

    # ----- Konten und Ordner -----
    def konto_anlegen(self, name: str, adresse: str, art: str = "imap") -> int:
        self.db.execute("insert or ignore into konten(name, adresse, art) values (?,?,?)", (name, adresse, art))
        self.db.commit()
        return self.db.execute("select id from konten where adresse=?", (adresse,)).fetchone()[0]

    def konto_einrichten(self, name, adresse, benutzer, imap_server, smtp_server, imap_port=993, smtp_port=465, art="imap") -> int:
        kid = self.konto_anlegen(name, adresse, art)
        self.db.execute("update konten set art=? where id=?", (art, kid))
        self.db.execute("update konten set benutzer=?, imap_server=?, imap_port=?, smtp_server=?, smtp_port=? where id=?",
                        (benutzer, imap_server, imap_port, smtp_server, smtp_port, kid))
        self.db.commit()
        return kid

    def konto_entfernen(self, kid: int) -> None:
        """Löscht das Konto samt allen lokalen Ordnern und Mails (auf dem Server bleibt alles, wie es ist)."""
        self.db.execute("delete from konten where id=?", (kid,))
        self.db.commit()

    def konten(self):
        return self.db.execute("select * from konten order by name").fetchall()

    def ordner_id(self, konto: int, name: str) -> int:
        self.db.execute("insert or ignore into ordner(konto, name) values (?,?)", (konto, name))
        self.db.commit()
        return self.db.execute("select id from ordner where konto=? and name=?", (konto, name)).fetchone()[0]

    def ordner_liste(self, konto: int):
        """Ordner mit Zahl der ungelesenen Mails."""
        return self.db.execute(
            "select o.id, o.name, count(n.id) as gesamt, coalesce(sum(1 - n.gelesen), 0) as ungelesen from ordner o "
            "left join nachrichten n on n.ordner = o.id where o.konto = ? group by o.id order by "
            "case o.name when 'INBOX' then 0 else 1 end, o.name", (konto,)).fetchall()

    def nachricht_entfernen(self, nid: int):
        """Nimmt eine Mail aus dem lokalen Speicher (nach erfolgreichem Verschieben oder Löschen auf dem Server)."""
        self.db.execute("delete from nachrichten where id=?", (nid,))
        self.db.commit()

    def ziel_ordner(self, konto: int, art: str):
        """(Name, ID) des Ordners eines Kontos für `art`: papierkorb, spam oder archiv – None, wenn es ihn nicht gibt."""
        merkmale = {"papierkorb": ("trash", "papierkorb", "deleted"), "spam": ("spam", "junk"),
                    "archiv": ("all mail", "alle nachrichten", "archiv", "archive"),
                    "gesendet": ("sent", "gesendet")}[art]
        ordner = self.db.execute("select id, name from ordner where konto=?", (konto,)).fetchall()
        for m in merkmale:  # erst der genauere Merkmal-Treffer, dann der nächste
            for o in sorted(ordner, key=lambda o: len(o["name"])):
                if m in o["name"].lower():
                    return o["name"], o["id"]
        return None

    def adressen(self, limit: int = 3000) -> list[str]:
        """Bekannte Absender-Adressen (häufigste zuerst) für die Vorschläge beim Schreiben, mit Namen wie „Max <max@x.de>“."""
        zeilen = self.db.execute(
            "select von, von_adresse, count(*) c from nachrichten where von_adresse like '%@%' group by lower(von_adresse) "
            "order by c desc limit ?", (limit,)).fetchall()
        aus = list(self.adressbuch.vorschlaege())       # eigene Kontakte zuerst
        bekannt = {k["adresse"].lower() for k in self.adressbuch.liste()}
        for z in zeilen:
            if z["von_adresse"].lower() in bekannt:
                continue
            name = (z["von"] or "").strip()
            aus.append(f"{name} <{z['von_adresse']}>" if name and name.lower() != z["von_adresse"].lower() and "," not in name else z["von_adresse"])
        return aus

    def schalter_setzen(self, konto: int, feld: str, wert: bool):
        if feld not in ("gemeinsam", "ki"):
            raise ValueError(feld)
        self.db.execute(f"update konten set {feld}=? where id=?", (int(wert), konto))
        self.db.commit()

    def signatur_html_setzen(self, konto: int, html: str) -> str:
        """Speichert die HTML-Signatur (bereinigt) und gibt zurück, was wirklich gespeichert wurde."""
        from .signatur import html_sauber
        sauber = html_sauber(html)
        self.db.execute("update konten set signatur_html=? where id=?", (sauber, konto))
        self.db.commit()
        return sauber

    def signatur_setzen(self, konto: int, text: str) -> None:
        from .signatur import sauber
        self.db.execute("update konten set signatur=? where id=?", (sauber(text), konto))
        self.db.commit()

    def tiefste_uid(self, ordner: int) -> int | None:
        r = self.db.execute("select (select tief from ordner where id=?), (select min(uid) from nachrichten where ordner=?)", (ordner, ordner)).fetchone()
        werte = [w for w in r if w is not None]
        return min(werte) if werte else None

    def tief_setzen(self, ordner: int, uid: int):
        self.db.execute("update ordner set tief=? where id=?", (uid, ordner))
        self.db.commit()   # nie eine Transaktion über Netzwerkzugriffe hinweg offen lassen

    # ----- Nachrichten -----
    def hoechste_uid(self, ordner: int) -> int:
        return self.db.execute("select coalesce(max(uid), 0) from nachrichten where ordner=?", (ordner,)).fetchone()[0]

    def speichern(self, konto: int, ordner: int, uid: int, m: dict, gelesen: bool = False) -> int | None:
        """Legt eine gelesene Mail ab (m kommt aus mailleser.lesen); gibt die neue ID zurück, bei Dublette None."""
        try:
            cur = self.db.execute(
                "insert into nachrichten(konto, ordner, uid, msgid, von, von_adresse, an, betreff, datum, gelesen, text, anhaenge, tracker, hat_html) "
                "values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (konto, ordner, uid, m.get("msgid"), m.get("von"), m.get("von_adresse"), m.get("an"), m.get("betreff"),
                 m.get("datum") or int(time.time()), int(gelesen), m.get("text", ""), "\n".join(m.get("anhaenge", [])),
                 int(m.get("tracker", False)), None if m.get("hat_html") is None else int(m["hat_html"])))
        except sqlite3.IntegrityError:
            return None
        return cur.lastrowid

    def fertig(self):
        self.db.commit()

    def schliessen(self) -> None:
        """Offene Transaktion verwerfen und die Verbindung schließen (mehrfaches Aufrufen ist harmlos)."""
        try:
            self.db.rollback()
            self.db.close()
        except sqlite3.Error:
            pass

    def nachrichten(self, ordner, grenze: int = 500, ab: int = 0):
        """Mails eines Ordners (ID) oder mehrerer zusammengefasster Ordner (Liste von IDs), neueste zuerst."""
        ids = [ordner] if isinstance(ordner, int) else list(ordner)
        return self.db.execute(
            "select id, von, von_adresse, betreff, datum, gelesen, markiert, anhaenge != '' as anhang, tracker, substr(text, 1, 160) as vorschau "
            f"from nachrichten where ordner in ({','.join('?' * len(ids))}) order by datum desc limit ? offset ?", (*ids, grenze, ab)).fetchall()

    def nachricht(self, nid: int):
        return self.db.execute("select * from nachrichten where id=?", (nid,)).fetchone()

    def ist_vertraut(self, adresse: str) -> bool:
        return bool(adresse) and self.db.execute("select 1 from vertraut where adresse=?", (adresse.lower(),)).fetchone() is not None

    def vertrauen_setzen(self, adresse: str, wert: bool):
        if wert:
            self.db.execute("insert or ignore into vertraut(adresse) values (?)", (adresse.lower(),))
        else:
            self.db.execute("delete from vertraut where adresse=?", (adresse.lower(),))
        self.db.commit()

    def _schreiben_ohne_absturz(self, sql: str, args: tuple) -> bool:
        """Kleine Schreibzugriffe der Oberfläche (gelesen, Stern): ist die Datenbank gerade vom Abruf gesperrt, geht die Mail
        trotzdem auf – die Markierung wird dann übersprungen, statt das Programm abstürzen zu lassen."""
        try:
            self.db.execute(sql, args)
            self.db.commit()
            return True
        except sqlite3.OperationalError:
            try:
                self.db.rollback()
            except sqlite3.Error:
                pass
            return False

    def html_merken(self, nid: int, hat_html: bool) -> bool:
        """Merkt, ob die Mail HTML (und damit Bilder) hat, damit nur solche Mails beim Öffnen Bilder laden."""
        return self._schreiben_ohne_absturz("update nachrichten set hat_html=? where id=?", (int(hat_html), nid))

    def lesen_setzen(self, nid: int, gelesen: bool = True) -> bool:
        return self._schreiben_ohne_absturz("update nachrichten set gelesen=? where id=?", (int(gelesen), nid))

    def ordner_gelesen(self, konto: int, ordner: int | None = None) -> int:
        """Markiert alle ungelesenen Mails eines Ordners (ohne Ordner: des ganzen Kontos) als gelesen; gibt die Zahl zurück (0 auch, wenn gesperrt)."""
        sql, arg = "update nachrichten set gelesen=1 where gelesen=0 and konto=?", [konto]
        if ordner is not None:
            sql, arg = sql + " and ordner=?", arg + [ordner]
        try:
            n = self.db.execute(sql, arg).rowcount
            self.db.commit()
            return max(n, 0)
        except sqlite3.OperationalError:
            try:
                self.db.rollback()
            except sqlite3.Error:
                pass
            return 0

    def markieren(self, nid: int, wert: bool) -> bool:
        return self._schreiben_ohne_absturz("update nachrichten set markiert=? where id=?", (int(wert), nid))

    ALLE = {"inbox": ("o.name = 'INBOX'", "Posteingang"), "ungelesen": ("n.gelesen = 0", "Ungelesen"),
            "markiert": ("n.markiert = 1", "Markiert"),
            "gesendet": ("(lower(o.name) like '%gesendet%' or lower(o.name) like '%sent%')", "Gesendet")}
    _SPALTEN = ("n.id, n.von, n.von_adresse, n.betreff, n.datum, n.gelesen, n.markiert, n.anhaenge != '' as anhang, n.tracker, "
                "k.adresse as konto_name, ")

    def sammel(self, art: str, grenze: int = 500, ab: int = 0):
        """Gemeinsame Ansicht über alle Konten (art: inbox, ungelesen, markiert, gesendet), neueste zuerst."""
        bed = self.ALLE[art][0]
        return self.db.execute(
            f"select {self._SPALTEN}substr(n.text, 1, 160) as vorschau from nachrichten n join ordner o on o.id = n.ordner "
            f"join konten k on k.id = n.konto where k.gemeinsam = 1 and {bed} order by n.datum desc limit ? offset ?", (grenze, ab)).fetchall()

    def stille(self, konto: int | None = None, grenze: int = 2000):
        """Mails im Posteingang, die nach den heutigen Regeln keinen Ton auslösen, mit dem auslösenden Wort. Nichts wird verschoben."""
        from . import todespost
        bed, arg = ("n.konto = ?", [konto]) if konto else ("k.gemeinsam = 1", [])
        zeilen = self.db.execute(
            f"select {self._SPALTEN}n.text from nachrichten n join ordner o on o.id = n.ordner "
            f"join konten k on k.id = n.konto where upper(o.name) = 'INBOX' and {bed} order by n.datum desc limit ?", (*arg, grenze))
        aus = []
        for z in zeilen:
            wort = todespost.grund(z["betreff"], z["text"])
            if wort:
                # ohne Konto-Schildchen, damit der Grund lesbar bleibt
                aus.append({**{k: z[k] for k in z.keys() if k not in ("text", "konto_name")}, "vorschau": f"stumm wegen: {wort}"})
        return aus

    def sammel_zaehler(self):
        """Ungelesen und Gesamtzahl je gemeinsamer Ansicht."""
        aus = {}
        for art, (bed, _) in self.ALLE.items():
            aus[art] = tuple(self.db.execute(
                f"select count(*), coalesce(sum(1 - n.gelesen), 0) from nachrichten n join ordner o on o.id = n.ordner "
                f"join konten k on k.id = n.konto where k.gemeinsam = 1 and {bed}").fetchone())
        return aus

    def suchen(self, eingabe: str, konto: int | None = None, grenze: int = 300):
        ausdruck = suchausdruck(eingabe)
        if not ausdruck:
            return []
        sql = ("select n.id, n.von, n.von_adresse, n.betreff, n.datum, n.gelesen, n.markiert, n.anhaenge != '' as anhang, n.tracker, "
               "k.adresse as konto_name, snippet(suche, 2, '[', ']', ' … ', 12) as vorschau from suche join nachrichten n on n.id = suche.rowid "
               "join konten k on k.id = n.konto where suche match ?")
        arg = [ausdruck]
        if konto:
            sql += " and n.konto = ?"
            arg.append(konto)
        else:
            sql += " and k.gemeinsam = 1"
        return self.db.execute(sql + " order by bm25(suche, 8.0, 3.0, 1.0) limit ?", (*arg, grenze)).fetchall()

    def heute(self, seit: int, grenze: int = 60):
        """Mails seit einem Zeitpunkt für die KI-Übersicht, ungelesene zuerst."""
        return self.db.execute(
            "select n.id, n.von, n.von_adresse, n.betreff, n.datum, n.gelesen, substr(n.text, 1, 600) as text from nachrichten n "
            "join konten k on k.id = n.konto where k.ki = 1 and n.datum >= ? order by n.gelesen asc, n.datum desc limit ?", (seit, grenze)).fetchall()
