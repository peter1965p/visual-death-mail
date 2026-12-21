"""Kalender-Logik ohne Oberfläche: Termine speichern, Datum und Uhrzeit in Mailtexten erkennen, Einladungen (.ics) lesen."""
import re
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

SCHEMA = """
create table if not exists termine (id integer primary key, titel text not null, beginn integer not null, ende integer not null,
    ganztag integer not null default 0, ort text default '', notiz text default '', wer text default '', erinnern integer default 15,
    erinnert integer not null default 0, uid text unique, mail integer);
create index if not exists termine_beginn on termine(beginn);
"""
FELDER = ("titel", "beginn", "ende", "ganztag", "ort", "notiz", "wer", "erinnern", "uid", "mail")
MONATE = {"januar": 1, "februar": 2, "märz": 3, "april": 4, "mai": 5, "juni": 6, "juli": 7, "august": 8, "september": 9, "oktober": 10,
          "november": 11, "dezember": 12}
WOCHENTAGE = ("montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag")


class Termine:
    def __init__(self, db):
        self.db = db
        db.executescript(SCHEMA)
        da = {r[1] for r in db.execute("pragma table_info(termine)")}
        for sp, typ in (("gkal", "text"), ("gid", "text"), ("basis", "text"), ("schmutzig", "integer not null default 0")):
            if sp not in da:  # Spalten für den Google-Abgleich nachrüsten
                db.execute(f"alter table termine add column {sp} {typ}")
        db.executescript("create table if not exists kalenderliste (id text primary key, konto integer, name text, haupt integer);"
                         "create table if not exists geloescht (gkal text not null, gid text not null, primary key (gkal, gid));")

    def kalender_liste(self):
        return self.db.execute("select * from kalenderliste order by haupt desc, name").fetchall()

    def speichern(self, t: dict, tid: int | None = None) -> int:
        werte = {f: t.get(f) for f in FELDER}
        for f, leer in (("ganztag", 0), ("ort", ""), ("notiz", ""), ("wer", "")):
            werte[f] = werte[f] if werte[f] is not None else leer
        werte["erinnern"] = 15 if werte["erinnern"] is None else werte["erinnern"]
        if tid is None and werte["uid"]:
            alt = self.db.execute("select id from termine where uid=?", (werte["uid"],)).fetchone()
            tid = alt[0] if alt else None
        if tid is None:
            cur = self.db.execute(f"insert into termine({','.join(FELDER)}) values ({','.join('?' * len(FELDER))})", [werte[f] for f in FELDER])
            tid = cur.lastrowid
            if t.get("gkal"):
                self.db.execute("update termine set gkal=?, schmutzig=1 where id=?", (t["gkal"], tid))
        else:
            self.db.execute(f"update termine set {','.join(f + '=?' for f in FELDER)}, erinnert=0, schmutzig=(gkal is not null) where id=?",
                            [werte[f] for f in FELDER] + [tid])
        self.db.commit()
        return tid

    def loeschen(self, tid: int):
        self.db.execute("insert or ignore into geloescht(gkal, gid) select gkal, gid from termine where id=? and gkal is not null and gid is not null", (tid,))
        self.db.execute("delete from termine where id=?", (tid,))
        self.db.commit()

    def zwischen(self, von: int, bis: int):
        return self.db.execute("select * from termine where beginn < ? and ende >= ? order by ganztag desc, beginn", (bis, von)).fetchall()

    def am(self, tag: date):
        von = int(datetime.combine(tag, datetime.min.time()).timestamp())
        return self.zwischen(von, int(datetime.combine(tag + timedelta(days=1), datetime.min.time()).timestamp()))

    def naechste(self, ab: int | None = None, grenze: int = 8):
        return self.db.execute("select * from termine where ende >= ? order by beginn limit ?", (int(time.time()) if ab is None else ab, grenze)).fetchall()

    def faellige(self, jetzt: int | None = None):
        """Termine, an die jetzt erinnert werden soll; jeder nur einmal."""
        jetzt = jetzt or int(time.time())
        z = self.db.execute("select * from termine where erinnert=0 and erinnern > 0 and beginn - erinnern * 60 <= ? and beginn >= ?",
                            (jetzt, jetzt - 300)).fetchall()
        for t in z:
            self.db.execute("update termine set erinnert=1 where id=?", (t["id"],))
        self.db.commit()
        return z


def datum_finden(text: str, bezug: date | None = None) -> tuple[date | None, tuple[int, int] | None]:
    """Erstes Datum und erste Uhrzeit in einem deutschen Text („am 5. Dezember um 14 Uhr", „12.01.2027", „morgen 9:30")."""
    bezug = bezug or date.today()
    t = text.lower()
    funde: list[tuple[int, date]] = []

    def merken(pos, j, m, tag):
        try:
            d = date(j or bezug.year, m, tag)
            if not j and d < bezug - timedelta(days=14):
                d = d.replace(year=d.year + 1)
            funde.append((pos, d))
        except ValueError:
            pass

    for m in re.finditer(r"(?<![\d.])(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})?(?!\d)", t):
        j = int(m[3]) if m[3] else None
        merken(m.start(), j + 2000 if j and j < 100 else j, int(m[2]), int(m[1]))
    for m in re.finditer(r"(?<!\d)(\d{1,2})\.?\s+(" + "|".join(MONATE) + r")(?:\s+(\d{4}))?", t):
        merken(m.start(), int(m[3]) if m[3] else None, MONATE[m[2]], int(m[1]))
    for m in re.finditer(r"\b(übermorgen|morgen|heute)\b", t):
        if not (m[1] == "morgen" and t[max(0, m.start() - 6):m.start()].endswith("guten ")):
            funde.append((m.start(), bezug + timedelta(days={"heute": 0, "morgen": 1, "übermorgen": 2}[m[1]])))
    for m in re.finditer(r"\b(?:am|nächsten|kommenden)\s+(" + "|".join(WOCHENTAGE) + r")\b", t):
        funde.append((m.start(), bezug + timedelta(days=(WOCHENTAGE.index(m[1]) - bezug.weekday()) % 7 or 7)))
    zeit = None
    m = re.search(r"(?<![\d.:])([01]?\d|2[0-3])(?::([0-5]\d)\s*(?:uhr|h\b)?|\.([0-5]\d)\s*uhr|\s*uhr(?:\s*([0-5]\d))?)", t)
    if m:
        zeit = (int(m[1]), int(m[2] or m[3] or m[4] or 0))
    return (min(funde)[1] if funde else None), zeit


def _ics_zeit(wert: str, parameter: str) -> tuple[int, bool]:
    if len(wert) == 8:  # nur Datum = ganztägig
        return int(datetime.strptime(wert, "%Y%m%d").timestamp()), True
    d = datetime.strptime(wert.rstrip("Z"), "%Y%m%dT%H%M%S")
    if wert.endswith("Z"):
        d = d.replace(tzinfo=timezone.utc)
    else:
        m = re.search(r"TZID=([^;:]+)", parameter)
        if m:
            try:
                d = d.replace(tzinfo=ZoneInfo(m[1].strip('"')))
            except Exception:  # noqa: BLE001 – unbekannte Zone (z. B. Outlook-Namen): als Ortszeit lesen
                pass
    return int(d.timestamp()), False


def ics_lesen(text: str) -> list[dict]:
    """Termine aus einer Einladung; Wiederholungen werden nur mit dem ersten Datum übernommen."""
    zeilen = re.sub(r"\r?\n[ \t]", "", text).splitlines()
    aus, t, tief = [], None, 0
    for z in zeilen:
        if z == "BEGIN:VEVENT":
            t, tief = {}, 0
        elif t is not None and z.startswith("BEGIN:"):
            tief += 1  # z. B. VALARM: dessen Felder gehören nicht zum Termin
        elif t is not None and tief and z.startswith("END:"):
            tief -= 1
        elif z == "END:VEVENT" and t is not None:
            if "beginn" in t:
                t.setdefault("titel", "(ohne Titel)")
                t.setdefault("ende", t["beginn"] + (86400 if t.get("ganztag") else 3600))
                if t.get("ganztag"):
                    t["ende"] = max(t["beginn"], t["ende"] - 1)
                aus.append(t)
            t = None
        elif t is not None and not tief and ":" in z:
            name, _, wert = z.partition(":")
            schluessel, _, par = name.partition(";")
            klar = wert.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")
            try:
                if schluessel == "DTSTART":
                    t["beginn"], t["ganztag"] = _ics_zeit(wert, par)
                elif schluessel == "DTEND":
                    t["ende"] = _ics_zeit(wert, par)[0]
                elif schluessel in ("SUMMARY", "LOCATION", "DESCRIPTION", "UID"):
                    t[{"SUMMARY": "titel", "LOCATION": "ort", "DESCRIPTION": "notiz", "UID": "uid"}[schluessel]] = klar
            except ValueError:
                pass
    return aus


PLANER_SCHEMA = """
create table if not exists projekte (id integer primary key, name text not null unique);
create table if not exists aufgaben (id integer primary key, projekt integer not null references projekte(id) on delete cascade,
    titel text not null, status text not null default 'offen', wer text default '', faellig integer, notiz text default '', mail integer);
create table if not exists folgen (von integer not null references aufgaben(id) on delete cascade,
    nach integer not null references aufgaben(id) on delete cascade, primary key (von, nach));
"""
STATUS = (("offen", "Offen"), ("laeuft", "In Arbeit"), ("fertig", "Fertig"))


class Planer:
    """Projekte, Aufgaben und „erst A, dann B"-Verbindungen."""
    def __init__(self, db):
        self.db = db
        db.executescript(PLANER_SCHEMA)

    def projekt_anlegen(self, name: str) -> int:
        self.db.execute("insert or ignore into projekte(name) values (?)", (name,))
        self.db.commit()
        return self.db.execute("select id from projekte where name=?", (name,)).fetchone()[0]

    def projekte(self):
        return self.db.execute("select * from projekte order by name").fetchall()

    def projekt_loeschen(self, pid: int):
        self.db.execute("delete from projekte where id=?", (pid,))
        self.db.commit()

    def aufgabe_speichern(self, projekt: int, t: dict, aid: int | None = None) -> int:
        werte = [t.get("titel") or "(ohne Titel)", t.get("status") or "offen", t.get("wer") or "", t.get("faellig"), t.get("notiz") or "", t.get("mail")]
        if aid is None:
            aid = self.db.execute("insert into aufgaben(titel, status, wer, faellig, notiz, mail, projekt) values (?,?,?,?,?,?,?)",
                                  werte + [projekt]).lastrowid
        else:
            self.db.execute("update aufgaben set titel=?, status=?, wer=?, faellig=?, notiz=?, mail=? where id=?", werte + [aid])
        self.db.commit()
        return aid

    def aufgaben(self, projekt: int):
        return self.db.execute("select * from aufgaben where projekt=? order by faellig is null, faellig, id", (projekt,)).fetchall()

    def status_setzen(self, aid: int, status: str):
        if status not in dict(STATUS):
            raise ValueError(status)
        self.db.execute("update aufgaben set status=? where id=?", (status, aid))
        self.db.commit()

    def aufgabe_loeschen(self, aid: int):
        self.db.execute("delete from aufgaben where id=?", (aid,))
        self.db.commit()

    def verbinden(self, von: int, nach: int) -> bool:
        """„nach" wartet auf „von". Kreise und Selbstbezug werden abgelehnt."""
        offen, gesehen = [nach], set()
        while offen:
            a = offen.pop()
            if a == von:
                return False
            if a not in gesehen:
                gesehen.add(a)
                offen += [r[0] for r in self.db.execute("select nach from folgen where von=?", (a,))]
        self.db.execute("insert or ignore into folgen(von, nach) values (?,?)", (von, nach))
        self.db.commit()
        return True

    def trennen(self, von: int, nach: int):
        self.db.execute("delete from folgen where von=? and nach=?", (von, nach))
        self.db.commit()

    def folgen(self, projekt: int):
        return [(r[0], r[1]) for r in self.db.execute(
            "select f.von, f.nach from folgen f join aufgaben a on a.id = f.von where a.projekt=?", (projekt,))]

    def blockiert(self, aid: int) -> bool:
        return self.db.execute("select 1 from folgen f join aufgaben a on a.id = f.von where f.nach=? and a.status != 'fertig'", (aid,)).fetchone() is not None


def verschieben(t, neuer_tag) -> tuple[int, int]:
    """Neuer Beginn und neues Ende, wenn ein Termin auf einen anderen Tag gezogen wird (Uhrzeit und Dauer bleiben)."""
    alt = datetime.fromtimestamp(t["beginn"])
    neu = int(datetime.combine(neuer_tag, alt.time()).timestamp())
    return neu, neu + (t["ende"] - t["beginn"])
