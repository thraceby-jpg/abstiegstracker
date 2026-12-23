"""Holt die laufende Saison von OpenLigaDB und erzeugt current.json."""
import glob, json, os, re, time, urllib.request
from datetime import datetime, timezone

SEASON = 2026
URL = f"https://api.openligadb.de/getmatchdata/bl1/{SEASON}"


def fetch_logo(name, url):
    """Lädt das Logo einmalig nach logos/ und gibt den lokalen Pfad zurück."""
    if not url:
        return ""
    if "upload.wikimedia.org" in url and "/thumb/" in url:
        url = re.sub(r"/\d+px-", "/120px-", url)   # größere Vorschau
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    for path in glob.glob(f"logos/{slug}.*"):
        return path.replace("\\", "/")
    req = urllib.request.Request(
        url, headers={"User-Agent": "abstiegstracker/1.0 (Hobbyprojekt)"})
    for attempt in range(1, 4):   # Server drosseln manchmal: bis zu 3 Versuche
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                ctype, data = r.headers.get_content_type(), r.read()
            break
        except Exception as e:
            if attempt == 3:
                print("Logo fehlgeschlagen:", name, e)
                return ""
            time.sleep(5 * attempt)
    ext = {"image/svg+xml": "svg", "image/png": "png", "image/gif": "gif",
           "image/jpeg": "jpg", "image/webp": "webp"}.get(ctype)
    if not ext:
        print("Logo unbekanntes Format:", name, ctype)
        return ""
    os.makedirs("logos", exist_ok=True)
    path = f"logos/{slug}.{ext}"
    with open(path, "wb") as f:
        f.write(data)
    return path


def build(matches, games=None, info=None):
    teams = {}
    for m in sorted(matches, key=lambda m: m["matchDateTimeUTC"]):
        if not m["matchIsFinished"]:
            continue
        # resultTypeID 2 = Endergebnis
        end = next((r for r in m["matchResults"] if r["resultTypeID"] == 2), None)
        if end is None:
            print("Kein Endergebnis:", m["matchID"])
            continue
        a, b = end["pointsTeam1"], end["pointsTeam2"]
        if info is not None:
            for key in ("team1", "team2"):
                t = m[key]
                info[t["teamName"]] = {"short": t.get("shortName") or "",
                                       "icon": t.get("teamIconUrl") or ""}
        for key, own, other in (("team1", a, b), ("team2", b, a)):
            points = teams.setdefault(m[key]["teamName"], [])
            if games is not None:
                rival = m["team2" if key == "team1" else "team1"]["teamName"]
                games.setdefault(m[key]["teamName"], []).append(
                    {"opponent": rival, "own": own, "other": other,
                     "home": key == "team1"})
            gain = 3 if own > other else 1 if own == other else 0
            points.append((points[-1] if points else 0) + gain)
    return teams


if __name__ == "__main__":
    with urllib.request.urlopen(URL, timeout=30) as r:
        games, info = {}, {}
        teams = build(json.load(r), games, info)
    for name, i in info.items():
        i["icon"] = fetch_logo(name, i["icon"])
    print(f"{sum(1 for i in info.values() if i['icon'])} von {len(info)} Logos vorhanden")
    data = {"season": SEASON,
            "updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "teams": teams, "games": games, "info": info}
    with open("current.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    for name, p in sorted(teams.items(), key=lambda t: t[1][-1], reverse=True):
        print(f"{name:28} {len(p):2} Spiele  {p[-1]:2} Punkte")
