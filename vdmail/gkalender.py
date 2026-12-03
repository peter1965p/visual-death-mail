"""Abgleich mit Google Kalender (Calendar API v3) in beide Richtungen.
Zu Google gehen nur Änderungen, die hier gemacht wurden, und nur die geänderten Felder. Einladungen an Teilnehmer werden nie verschickt."""
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html import unescape

BASIS = "https://www.googleapis.com/calendar/v3"
SCOPE = "https://www.googleapis.com/auth/calendar"
ZURUECK, VORAUS = 90, 400  # Tage


class KalenderFehler(Exception):
    pass


def anfrage_mit(token: str):
    def anfrage(methode: str, pfad: str, koerper: dict | None = None):
        r = urllib.request.Request(BASIS + pfad, method=methode, data=json.dumps(koerper).encode() if koerper is not None else None,
                                   headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=30) as a:
                roh = a.read()
                return json.loads(roh) if roh else {}
        except urllib.error.HTTPError as e:
            if e.code in (404, 410) and methode in ("DELETE", "PATCH"):
                return {"weg": True}
            try:
                grund = json.loads(e.read())["error"]["message"]
            except Exception:  # noqa: BLE001
                grund = e.reason
            raise KalenderFehler(f"Google Kalender: {e.code} {str(grund)[:200]}") from e
        except OSError as e:
            raise KalenderFehler(f"Google Kalender nicht erreichbar: {e}") from e
    return anfrage


def klartext(t: str) -> str:
    t = re.sub(r"<br\s*/?>|</p>|</div>|</li>", "\n", t or "")
    return re.sub(r"\n{3,}", "\n\n", unescape(re.sub(r"<(?!https?:)[^>]+>", "", t))).strip()[:4000]


def von_google(e: dict) -> dict:
    s, en = e["start"], e["end"]
    if "date" in s:  # ganztägig: Google nennt als Ende den Folgetag
        b = datetime.fromisoformat(s["date"])
        x = max(b, datetime.fromisoformat(en["date"]) - timedelta(days=1)).replace(hour=23, minute=59)
        ganz = 1
    else:
        b, x, ganz = datetime.fromisoformat(s["dateTime"]), datetime.fromisoformat(en["dateTime"]), 0
    return {"titel": e.get("summary") or "(ohne Titel)", "beginn": int(b.timestamp()), "ende": int(x.timestamp()), "ganztag": ganz,
            "ort": e.get("location", ""), "notiz": klartext(e.get("description"))}


def zu_google(t: dict, felder=("titel", "beginn", "ende", "ganztag", "ort", "notiz")) -> dict:
    k = {}
    if "titel" in felder:
        k["summary"] = t["titel"]
    if "ort" in felder:
        k["location"] = t["ort"] or ""
    if "notiz" in felder:
        k["description"] = t["notiz"] or ""
    if {"beginn", "ende", "ganztag"} & set(felder):
        b, e = datetime.fromtimestamp(t["beginn"]), datetime.fromtimestamp(t["ende"])
        if t["ganztag"]:
            k["start"] = {"date": b.date().isoformat(), "dateTime": None}
            k["end"] = {"date": (e.date() + timedelta(days=1)).isoformat(), "dateTime": None}
        else:
            k["start"] = {"dateTime": b.astimezone().isoformat(timespec="seconds"), "date": None}
            k["end"] = {"dateTime": e.astimezone().isoformat(timespec="seconds"), "date": None}
    return k


def _seiten(anfrage, pfad: str, parameter: dict):
    marke = None
    while True:
        q = dict(parameter, **({"pageToken": marke} if marke else {}))
        d = anfrage("GET", pfad + "?" + urllib.parse.urlencode(q))
        yield from d.get("items", [])
        marke = d.get("nextPageToken")
        if not marke:
            return


def _kid(kalender: str) -> str:
    return urllib.parse.quote(kalender, safe="")


def abgleichen(db, konto: int, anfrage, jetzt: datetime | None = None) -> dict:
    """Erst eigene Änderungen hochschieben, dann den Stand von Google holen. Gibt Zähler zurück."""
    jetzt = jetzt or datetime.now(timezone.utc)
    zahl = {"neu": 0, "geaendert": 0, "weg": 0, "hoch": 0}
    liste = [k for k in _seiten(anfrage, "/users/me/calendarList", {"maxResults": 250}) if k.get("accessRole") in ("owner", "writer")]
    db.execute("delete from kalenderliste where konto=?", (konto,))
    for k in liste:
        db.execute("insert or replace into kalenderliste(id, konto, name, haupt) values (?,?,?,?)",
                   (k["id"], konto, k.get("summaryOverride") or k.get("summary") or k["id"], int(bool(k.get("primary")))))
    db.commit()
    eigene = {k["id"] for k in liste}

    # 1) Löschungen und Änderungen von hier
    for g in db.execute("select * from geloescht").fetchall():
        if g["gkal"] in eigene:
            anfrage("DELETE", f"/calendars/{_kid(g['gkal'])}/events/{_kid(g['gid'])}?sendUpdates=none")
            db.execute("delete from geloescht where gid=? and gkal=?", (g["gid"], g["gkal"]))
            db.commit()
            zahl["hoch"] += 1
    for t in db.execute("select * from termine where schmutzig=1 and gkal is not null").fetchall():
        if t["gkal"] not in eigene:
            continue
        if t["gid"]:
            basis = json.loads(t["basis"] or "{}")
            felder = [f for f in ("titel", "beginn", "ende", "ganztag", "ort", "notiz") if basis.get(f) != t[f]]
            if felder:
                if {"beginn", "ende", "ganztag"} & set(felder):
                    felder = list({*felder, "beginn", "ende", "ganztag"})
                anfrage("PATCH", f"/calendars/{_kid(t['gkal'])}/events/{_kid(t['gid'])}?sendUpdates=none", zu_google(dict(t), felder))
                zahl["hoch"] += 1
            db.execute("update termine set schmutzig=0 where id=?", (t["id"],))
        else:
            koerper = zu_google(dict(t))
            for teil in ("start", "end"):
                koerper[teil] = {k: v for k, v in koerper[teil].items() if v}
            a = anfrage("POST", f"/calendars/{_kid(t['gkal'])}/events?sendUpdates=none", koerper)
            db.execute("update termine set schmutzig=0, gid=?, uid=? where id=?", (a["id"], f"gcal:{t['gkal']}:{a['id']}", t["id"]))
            zahl["hoch"] += 1
        db.commit()

    # 2) Stand von Google
    von, bis = jetzt - timedelta(days=ZURUECK), jetzt + timedelta(days=VORAUS)
    for k in liste:
        name = k.get("summaryOverride") or k.get("summary") or k["id"]
        if k.get("primary"):
            name = name.split("@")[0]
        events = list(_seiten(anfrage, f"/calendars/{_kid(k['id'])}/events",
                              {"singleEvents": "true", "maxResults": 2500, "timeMin": von.isoformat(), "timeMax": bis.isoformat()}))
        gesehen = set()
        for e in events:  # erst wenn alles da ist, wird auch gelöscht
            if e.get("status") == "cancelled" or "start" not in e:
                continue
            gesehen.add(e["id"])
            neu = von_google(e)
            basis = json.dumps(neu, ensure_ascii=False)
            uid = f"gcal:{k['id']}:{e['id']}"  # derselbe Termin kann in zwei Kalendern stehen
            alt = db.execute("select * from termine where (gid=? and gkal=?) or (gkal is null and uid=?)", (e["id"], k["id"], "gcal:" + e["id"])).fetchone()
            if alt is None:
                db.execute("insert into termine(titel, beginn, ende, ganztag, ort, notiz, wer, erinnern, uid, gkal, gid, basis) "
                           "values (?,?,?,?,?,?,?,?,?,?,?,?)", (*neu.values(), name, 0 if neu["ganztag"] else 15, uid, k["id"], e["id"], basis))
                zahl["neu"] += 1
            elif not alt["schmutzig"] and (alt["basis"] != basis or alt["gkal"] != k["id"]):
                verlegt = alt["beginn"] != neu["beginn"]
                db.execute("update termine set titel=?, beginn=?, ende=?, ganztag=?, ort=?, notiz=?, uid=?, gkal=?, gid=?, basis=?, erinnert=? where id=?",
                           (*neu.values(), uid, k["id"], e["id"], basis, 0 if verlegt else alt["erinnert"], alt["id"]))
                zahl["geaendert"] += 1
        for t in db.execute("select id, gid from termine where gkal=? and schmutzig=0 and gid is not null and beginn >= ? and beginn < ?",
                            (k["id"], int(von.timestamp()) + 86400, int(bis.timestamp()) - 86400)).fetchall():
            if t["gid"] not in gesehen:
                db.execute("delete from termine where id=?", (t["id"],))
                zahl["weg"] += 1
        db.commit()
    return zahl
