"""X-Bot für @TrackerAbstieg. Ohne BOT_LIVE=true werden Texte nur angezeigt."""
import json, os, re
from datetime import datetime, timezone

SITE = "https://abstiegstracker.de/"
STATE = "bot_state.json"
LIVE = os.environ.get("BOT_LIVE") == "true"


def load(path, default=None):
    if default is not None and not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


history = load("history.json")
current = load("current.json")
TEAMS = current["teams"]


def slug(name):
    name = name.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        name = name.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", name).strip("-")


def risk(name):
    """Wie auf der Website: Anteil ähnlicher Teams (±1 Punkt) auf Platz 16-18."""
    n, p = len(TEAMS[name]), TEAMS[name][-1]
    similar = [r for r in history if abs(r["points"][n - 1] - p) <= 1]
    if not similar:
        return 0
    return round(100 * sum(r["outcome"] != "gerettet" for r in similar) / len(similar))


def weight(text):
    """Zeichenzählung wie bei X: Link = 23, Emojis = 2."""
    text = re.sub(r"https://\S+", "x" * 23, text)
    return sum(2 if ord(c) > 0x2100 else 1 for c in text)


def post_text(head, lines, link=SITE):
    lines = list(lines)
    while True:
        text = "\n".join([head, *lines, link])
        if weight(text) <= 280 or not lines:
            return text
        lines.pop()


def ranking():
    return sorted(TEAMS, key=lambda t: (-risk(t), TEAMS[t][-1]))


def matchday():
    """Höchster Spieltag, den mindestens 16 Teams absolviert haben (1 Nachholspiel ok)."""
    for n in range(34, 0, -1):
        if sum(len(p) >= n for p in TEAMS.values()) >= 16:
            return n
    return 0


def report():
    lines = []
    for name in ranking()[:4]:
        r = risk(name)
        icon = "🔴" if r >= 55 else "🟠" if r >= 30 else "🟡"
        lines.append(f"{icon} {name}: {TEAMS[name][-1]} Pkt, Risiko {r}%")
    return post_text(f"Abstiegscheck nach Spieltag {matchday()}", lines)


def specials():
    """Liste aus (Schlüssel, Text) für außergewöhnliche Entwicklungen."""
    out = []
    for name, games in current.get("games", {}).items():
        n, link = len(games), SITE + "#" + slug(name)
        losses = winless = 0
        for g in reversed(games):
            if g["own"] >= g["other"]:
                break
            losses += 1
        for g in reversed(games):
            if g["own"] > g["other"]:
                break
            winless += 1
        last = games[-1] if games else None
        if losses >= 5:
            out.append((f"losses:{name}:{n}", f"{losses} Niederlagen in Folge für {name}."))
        elif winless >= 8:
            out.append((f"winless:{name}:{n}", f"{name} wartet seit {winless} Spielen auf einen Sieg."))
        elif last and last["other"] - last["own"] >= 5:
            out.append((f"heavy:{name}:{n}", f"{name} verliert {last['own']}:{last['other']} gegen {last['opponent']}."))
        else:
            continue
        key, head = out[-1]
        out[-1] = (key, post_text("🚨 " + head, [f"Historisches Abstiegsrisiko: {risk(name)}%"], link))
    return out


def facts():
    """Liste aus (Schlüssel, Text), passend zum aktuellen Spieltag zuerst."""
    out = []
    day = max(matchday(), 1)
    for n in sorted(range(5, 34), key=lambda n: abs(n - day)):
        stayed = min((r for r in history if r["outcome"] == "gerettet"), key=lambda r: r["points"][n - 1])
        fell = max((r for r in history if r["outcome"] == "abgestiegen"), key=lambda r: r["points"][n - 1])
        out.append((f"escape:{stayed['team']}:{stayed['season']}", post_text("Fun Fact 📊", [
            f"Nur {stayed['points'][n-1]} Punkte nach {n} Spielen und trotzdem drin geblieben: {stayed['team']} {stayed['season']}."])))
        out.append((f"fall:{fell['team']}:{fell['season']}", post_text("Fun Fact 📊", [
            f"{fell['points'][n-1]} Punkte nach {n} Spielen und trotzdem abgestiegen: {fell['team']} {fell['season']}."])))
    # Ein Rückblick je Saison: Wie viele Punkte reichten für Platz 15?
    for r in sorted((r for r in history if r["rank"] == 15), key=lambda r: r["season"], reverse=True):
        out.append((f"line:{r['season']}", post_text("Fun Fact 📊", [
            f"Saison {r['season']}: {r['team']} wurde mit {r['points'][-1]} Punkten 15. und blieb drin."])))
    return out


def focus(name):
    games = current.get("games", {}).get(name, [])
    form = "".join("✅" if g["own"] > g["other"] else "❌" if g["own"] < g["other"] else "➖" for g in games[-5:])
    n, p = len(TEAMS[name]), TEAMS[name][-1]
    return post_text(f"Team-Fokus: {name} 🔍", [
        f"{p} Punkte aus {n} Spielen",
        f"Tore {sum(g['own'] for g in games)}:{sum(g['other'] for g in games)}",
        f"Form: {form}",
        f"Historisches Abstiegsrisiko: {risk(name)}%",
    ], SITE + "#" + slug(name))


TOKEN_FILE = "x_token.enc"   # verschlüsselter Refresh Token (X tauscht ihn jedes Mal aus)


def access_token():
    import base64, hashlib, requests
    from cryptography.fernet import Fernet, InvalidToken
    env = os.environ
    box = Fernet(base64.urlsafe_b64encode(hashlib.sha256(env["TOKEN_KEY"].encode()).digest()))
    candidates = []
    if os.path.exists(TOKEN_FILE):
        try:
            with open(TOKEN_FILE, "rb") as f:
                candidates.append(box.decrypt(f.read()).decode())
        except InvalidToken:
            print("Gespeicherter Token nicht lesbar (TOKEN_KEY geändert?)")
    candidates.append(env["X_REFRESH_TOKEN"])   # Startwert bzw. neu erzeugter Token
    for token in candidates:
        r = requests.post("https://api.x.com/2/oauth2/token",
                          auth=(env["X_CLIENT_ID"], env["X_CLIENT_SECRET"]),
                          data={"grant_type": "refresh_token", "refresh_token": token},
                          timeout=30)
        if r.status_code == 200:
            data = r.json()
            with open(TOKEN_FILE, "wb") as f:   # sofort sichern
                f.write(box.encrypt(data["refresh_token"].encode()))
            return data["access_token"]
        print("Token-Erneuerung abgelehnt:", r.status_code, r.json().get("error_description", ""))
    raise SystemExit("Keine Anmeldung möglich. Neuen Refresh Token erzeugen und als Secret speichern.")


def send(text):
    import requests
    r = requests.post("https://api.x.com/2/tweets", json={"text": text},
                      headers={"Authorization": f"Bearer {access_token()}"}, timeout=30)
    if r.status_code != 201:
        raise SystemExit(f"X-Fehler {r.status_code}: {r.text}")


def pick(state, now):
    """Höchstens ein Beitrag pro Lauf. Gibt Text zurück und merkt ihn im Status."""
    day, today = matchday(), now.date().isoformat()
    if day > state["report"]:
        state["report"] = day
        return report()
    if state.get("special_day") != today:
        for key, text in specials():
            if key not in state["done"]:
                state["done"].append(key)
                state["special_day"] = today
                return text
    if now.hour < 9:
        return None
    year, week, weekday = now.isocalendar()
    slot = f"slot:{year}-{week}-{weekday}"
    if slot in state["done"]:
        return None
    if weekday in (2, 5):                      # Dienstag und Freitag: Fun Fact
        for key, text in facts():
            if key not in state["done"]:
                state["done"] += [key, slot]
                return text
    if weekday == 4 and week % 2 == 0:         # jeden zweiten Donnerstag
        order = ranking()
        name = order[state["focus"] % len(order)]
        state["focus"] += 1
        state["done"].append(slot)
        return focus(name)
    return None


def fresh_state():
    # Beim Start nichts Altes nachposten
    return {"season": current["season"], "report": matchday(), "focus": 0,
            "done": [key for key, _ in specials()]}


BUDGET = 40.0                          # US-Dollar je Kalenderjahr
COST_LINK, COST_PLAIN = 0.20, 0.015


def fillers():
    """Beiträge ohne Link (günstig). Keine Web-Adresse in den Text schreiben!"""
    out, day = [], matchday()
    if day:
        order = ranking()
        out.append((f"ask:{day}", "Wer steigt am Ende direkt ab? 🤔\nAktuell mit dem höchsten historischen Risiko: "
                    f"{order[0]} und {order[1]}.\nDein Tipp?"))
        stayed = [r["points"][day - 1] for r in history if r["outcome"] == "gerettet"]
        fell = [r["points"][day - 1] for r in history if r["outcome"] == "abgestiegen"]
        out.append((f"avg:{day}", f"Nach {day} Spielen hatten spätere Absteiger im Schnitt "
                    f"{sum(fell)/len(fell):.1f} Punkte, Gerettete {sum(stayed)/len(stayed):.1f}.".replace(".", ",", 2)))
        for name in order:
            n, p = len(TEAMS[name]), TEAMS[name][-1]
            out.append((f"club:{name}:{n}", f"{name}: {p} Punkte aus {n} Spielen.\n"
                        f"Historisches Abstiegsrisiko: {risk(name)}%.\nWas traut ihr dem Verein noch zu?"))
    for season_name in sorted({r["season"] for r in history}, reverse=True):
        down = [r["team"] for r in sorted(history, key=lambda r: r["rank"])
                if r["season"] == season_name and r["outcome"] == "abgestiegen"]
        out.append((f"down:{season_name}", f"Rückblick {season_name}: Direkt abgestiegen sind "
                    f"{', '.join(down)}.\nWer erinnert sich noch?"))
    return out


def next_post(state, now):
    """Reguläre Beiträge zuerst; nach 2 Tagen Pause ein Beitrag ohne Link."""
    text = pick(state, now)
    if text is None and now.hour >= 9:
        last = state.get("last_post")
        if last is None or (now.date() - datetime.fromisoformat(last).date()).days >= 2:
            for key, filler in fillers():
                if key not in state["done"] and weight(filler) <= 280:
                    state["done"].append(key)
                    return filler
    return text


def within_budget(state, text, now):
    spent = state.setdefault("spent", {})
    year = str(now.year)
    total = spent.get(year, 0) + (COST_LINK if "https://" in text else COST_PLAIN)
    if total > BUDGET:
        return False
    spent[year] = round(total, 3)
    return True


if __name__ == "__main__":
    if not LIVE:
        samples = [report(), facts()[0][1], focus(ranking()[0])] + [t for _, t in specials()[:2]]
        samples += [t for _, t in fillers()[:3]]
        for text in samples:
            print(f"--- TEST ({weight(text)} Zeichen) ---\n{text}\n")
        raise SystemExit(0)
    state = load(STATE, {})
    if state.get("season") != current["season"]:
        state = fresh_state()
    now = datetime.now(timezone.utc)
    text = next_post(state, now)
    if text and within_budget(state, text, now):
        send(text)          # Status erst nach erfolgreichem Senden speichern
        state["last_post"] = now.date().isoformat()
        print(text)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
