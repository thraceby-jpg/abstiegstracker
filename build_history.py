"""Erzeugt history.json aus gemeinfreien Daten (CC0): footballcsv und openfootball."""
import csv, io, json, urllib.request
from datetime import datetime

FOOTBALL = "https://raw.githubusercontent.com/openfootball/football.json/master/{}-{:02d}/de.1.json"
CSV = "https://raw.githubusercontent.com/footballcsv/deutschland/master/{}s/{}-{:02d}/de.1.csv"


def get(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def openfootball(year):
    """Liste aus (Datum, Heim, Gast, Tore Heim, Tore Gast)."""
    data = get(FOOTBALL.format(year, (year + 1) % 100))["matches"]
    out = []
    for m in data:
        score = m.get("score")
        # Meist {"ft": [2, 1]}, vereinzelt (0:0) direkt [0, 0]
        ft = score.get("ft") if isinstance(score, dict) else score
        if ft:
            out.append((m["date"] + m.get("time", ""), m["team1"], m["team2"], *ft))
    return out


def footballcsv(year):
    url = CSV.format(year // 10 * 10, year, (year + 1) % 100)
    with urllib.request.urlopen(url, timeout=30) as r:
        rows = csv.DictReader(io.StringIO(r.read().decode("utf-8-sig")))
        out = []
        for m in rows:
            date = datetime.strptime(m["Date"].strip(), "%a %b %d %Y").isoformat()
            h, g = m["FT"].split("-")
            out.append((date, m["Team 1"], m["Team 2"], int(h), int(g)))
    return out


def complete(matches):
    pairs = {(m[1], m[2]) for m in matches}
    games = {}
    for m in matches:
        for team in m[1:3]:
            games[team] = games.get(team, 0) + 1
    return len(matches) == len(pairs) == 306 and len(games) == 18 and set(games.values()) == {34}


def load(year):
    source = openfootball if year >= 2010 else footballcsv
    try:
        matches = source(year)
    except Exception as e:
        print(f"  {year}: {e}")
        return None, None
    if not complete(matches):
        print(f"  {year}: unvollständig ({len(matches)} Spiele)")
        return None, None
    return source.__name__, sorted(matches)


def season(matches, year):
    teams = {}
    for _, home, away, h, a in matches:
        for name, own, other in ((home, h, a), (away, a, h)):
            t = teams.setdefault(name, {"points": [], "diff": 0, "goals": 0})
            last = t["points"][-1] if t["points"] else 0
            t["points"].append(last + (3 if own > other else 1 if own == other else 0))
            t["diff"] += own - other
            t["goals"] += own
    table = sorted(teams, key=lambda n: (teams[n]["points"][-1], teams[n]["diff"],
                                         teams[n]["goals"]), reverse=True)
    result = []
    for rank, name in enumerate(table, 1):
        if rank <= 15:
            outcome = "gerettet"
        elif rank == 16 and year >= 2008:
            outcome = "relegation"
        else:
            outcome = "abgestiegen"
        result.append({"season": f"{year}/{(year + 1) % 100:02d}", "team": name,
                       "points": teams[name]["points"], "rank": rank, "outcome": outcome})
    return result


if __name__ == "__main__":
    data, missing = [], []
    for year in range(1995, 2026):
        source, matches = load(year)
        if matches is None:
            missing.append(year)
            continue
        rows = season(matches, year)
        data += rows
        print(f"{year} ok ({source}) Meister: {rows[0]['team']}, {rows[0]['points'][-1]} Punkte")
    if not data:
        raise SystemExit("Keine Daten geladen, history.json bleibt unverändert.")
    with open("history.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Fertig: {len(data) // 18} Saisons. Fehlend: {missing or 'keine'}")
