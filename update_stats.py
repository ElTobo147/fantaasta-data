import json, re, codecs, requests
from datetime import datetime

HEADERS = {"User-Agent": "Mozilla/5.0"}

# 1. Scarica squadre e rose aggiornate da ESPN (Serie A = ita.1)
def get_espn_rosters():
    rosters = {}
    url = "https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/teams?limit=30"
    teams = requests.get(url, headers=HEADERS, timeout=20).json()["sports"][0]["leagues"][0]["teams"]
    pos_map = {"G": "P", "D": "D", "M": "C", "F": "A"}
    for t in teams:
        tid = t["team"]["id"]
        abbr = t["team"]["abbreviation"]
        r_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/teams/{tid}/roster"
        data = requests.get(r_url, headers=HEADERS, timeout=20).json()
        for p in data.get("athletes", []):
            name = p.get("displayName", "")
            pos = p.get("position", {}).get("abbreviation", "M")[0].upper()
            rosters[name.lower()] = {"name": name, "team": abbr, "role": pos_map.get(pos, "C")}
    return rosters

# 2. Scarica le ultime 3 stagioni reali da Understat (Gol, Assist, xG, xA, Presenze)
def get_understat_3y():
    now = datetime.now()
    curr_season = now.year if now.month >= 8 else now.year - 1
    seasons = [(curr_season, 0.50), (curr_season - 1, 0.30), (curr_season - 2, 0.20)]
    stats = {}
    for year, weight in seasons:
        url = f"https://understat.com/league/Serie_A/{year}"
        html = requests.get(url, headers=HEADERS, timeout=20).text
        m = re.search(r"playersData\s*=\s*JSON\.parse\('(.+?)'\)", html)
        if not m:
            continue
        players = json.loads(codecs.decode(m.group(1), "unicode_escape"))
        for p in players:
            key = p["player_name"].lower()
            s = stats.setdefault(key, {
                "name": p["player_name"], "team": p["team_title"][:3].upper(),
                "pos": p["position"], "w": 0, "g": 0, "a": 0, "xg": 0, "xa": 0, "apps": 0
            })
            s["w"] += weight
            s["g"] += float(p["goals"]) * weight
            s["a"] += float(p["assists"]) * weight
            s["xg"] += float(p["xG"]) * weight
            s["xa"] += float(p["xA"]) * weight
            s["apps"] += float(p["games"]) * weight
    return stats

def map_understat_role(pos):
    if "GK" in pos: return "P"
    if "D" in pos: return "D"
    if "F" in pos: return "A"
    return "C"

# 3. Unisce ESPN + Understat e salva giocatori.json
espn = get_espn_rosters()
understat = get_understat_3y()
output = []

for i, (key, u) in enumerate(understat.items(), start=1):
    w = u["w"] or 1
    g, a = round(u["g"] / w, 1), round(u["a"] / w, 1)
    xg, xa = round(u["xg"] / w, 1), round(u["xa"] / w, 1)
    apps = round(u["apps"] / w)
    # Match con ESPN (nome esatto o cognome)
    match = espn.get(key) or next((v for k, v in espn.items() if key.split()[-1] in k), None)
    role = match["role"] if match else map_understat_role(u["pos"])
    team = match["team"] if match else u["team"]
    # Stima Fantamedia realistica da bonus/presenze
    fm = round(min(8.5, max(5.4, 6.0 + (g * 0.08) + (a * 0.04) - (0.3 if role == "P" else 0))), 2)
    output.append({
        "id": i, "name": u["name"], "team": team, "role": role,
        "tier": "target", "g": g, "a": a, "xg": xg, "xa": xa, "apps": apps, "fm": fm
    })

with open("giocatori.json", "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2)

print(f"Aggiornati {len(output)} giocatori!")
