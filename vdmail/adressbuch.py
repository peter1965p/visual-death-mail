"""Adressbuch: eigene Kontakte in der Mail-Datenbank. Die Vorschläge beim Schreiben nehmen erst diese Kontakte, dann die bekannten Absender."""
import re
import sqlite3

SCHEMA = """
create table if not exists kontakte (
    id integer primary key, name text not null default '', adresse text not null collate nocase unique,
    telefon text not null default '', firma text not null default '', notiz text not null default '');
"""
# Absender, die man nie anschreibt: Systemadressen, Newsletter-Versender
MASCHINE = re.compile(r"(no-?reply|do-?not-?reply|mailer-daemon|postmaster|bounce|newsletter|notification|alert|info@|support@|mailing)", re.I)
FELDER = ("name", "adresse", "telefon", "firma", "notiz")
MAX = {"name": 120, "adresse": 254, "telefon": 40, "firma": 120, "notiz": 2000}


class Adressbuch:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        db.executescript(SCHEMA)

    @staticmethod
    def sauber(daten: dict) -> dict:
        """Gekürzt, ohne Zeilenumbrüche (außer in der Notiz), Adresse in Kleinbuchstaben."""
        aus = {}
        for f in FELDER:
            w = str(daten.get(f) or "").replace("\x00", "").strip()
            if f != "notiz":
                w = re.sub(r"\s+", " ", w)
            aus[f] = w[:MAX[f]]
        aus["adresse"] = aus["adresse"].lower()
        if not re.fullmatch(r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+", aus["adresse"]):
            raise ValueError("Bitte eine gültige Adresse eintragen (name@beispiel.de).")
        return aus

    def speichern(self, daten: dict, kid: int | None = None) -> int:
        d = self.sauber(daten)
        try:
            if kid is None:
                c = self.db.execute("insert into kontakte(name, adresse, telefon, firma, notiz) values (?,?,?,?,?)",
                                    (d["name"], d["adresse"], d["telefon"], d["firma"], d["notiz"]))
                kid = c.lastrowid
            else:
                self.db.execute("update kontakte set name=?, adresse=?, telefon=?, firma=?, notiz=? where id=?",
                                (d["name"], d["adresse"], d["telefon"], d["firma"], d["notiz"], kid))
            self.db.commit()
        except sqlite3.IntegrityError:
            self.db.rollback()
            raise ValueError(f"{d['adresse']} gibt es im Adressbuch schon.") from None
        return kid

    def loeschen(self, kid: int) -> None:
        self.db.execute("delete from kontakte where id=?", (kid,))
        self.db.commit()

    def liste(self, suche: str = ""):
        s = f"%{suche.strip()}%"
        if not suche.strip():
            return self.db.execute("select * from kontakte order by lower(case when name='' then adresse else name end)").fetchall()
        return self.db.execute(
            "select * from kontakte where name like ?1 or adresse like ?1 or firma like ?1 or telefon like ?1 or notiz like ?1 "
            "order by lower(case when name='' then adresse else name end)", (s,)).fetchall()

    def anzeige(self, k) -> str:
        """„Name <adresse>“ für Empfängerfelder."""
        return f"{k['name']} <{k['adresse']}>" if k["name"] and "," not in k["name"] else k["adresse"]

    def vorschlaege(self) -> list[str]:
        return [self.anzeige(k) for k in self.liste()]

    def aus_mails_uebernehmen(self, mindestens: int = 2, limit: int = 500) -> int:
        """Nimmt Menschen, die dir mehrfach geschrieben haben, ins Adressbuch (ohne Systemadressen und Newsletter). Gibt die Zahl neuer Kontakte zurück."""
        zeilen = self.db.execute(
            "select max(von) von, lower(von_adresse) adr, count(*) c from nachrichten where von_adresse like '%@%' "
            "group by lower(von_adresse) having c >= ? order by c desc limit ?", (mindestens, limit * 3)).fetchall()
        neu = 0
        for z in zeilen:
            if neu >= limit:
                break
            if MASCHINE.search(z["adr"]) or MASCHINE.search(z["von"] or ""):
                continue
            name = (z["von"] or "").strip()
            if name.lower() == z["adr"]:
                name = ""
            try:
                c = self.db.execute("insert or ignore into kontakte(name, adresse) values (?,?)", (name[:120], z["adr"][:254]))
                neu += c.rowcount
            except sqlite3.Error:
                continue
        self.db.commit()
        return neu

    def aus_vcard(self, text: str) -> int:
        """Liest eine .vcf-Datei (Thunderbird, Google, Handy). Gibt die Zahl neuer Kontakte zurück."""
        neu = 0
        for block in re.findall(r"BEGIN:VCARD(.*?)END:VCARD", text.replace("\r\n", "\n"), re.S | re.I):
            block = re.sub(r"\n[ \t]", "", block)   # gefaltete Zeilen
            def feld(name):
                m = re.search(rf"^{name}[^:\n]*:(.*)$", block, re.M | re.I)
                return m.group(1).strip() if m else ""
            mail = feld("EMAIL")
            if not mail:
                continue
            name = feld("FN") or " ".join(reversed([x for x in feld("N").split(";")[:2] if x]))
            try:
                self.speichern({"name": name, "adresse": mail, "telefon": feld("TEL"), "firma": feld("ORG").replace(";", " ")})
                neu += 1
            except ValueError:
                continue
        return neu
