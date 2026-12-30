import codecs
from datetime import datetime
import json
import re
import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    ),
    "X-Requested-With": "XMLHttpRequest",
}


def get_espn_rosters():
  rosters = {}
  url = "https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/teams?limit=30"
  resp = requests.get(url, headers=HEADERS, timeout=20).json()
  teams = resp["sports"][0]["leagues"][0]["teams"]
  pos_map = {"G": "P", "D": "D", "M": "C", "F": "A"}

  for t in teams:
    tid = t["team"]["id"]
    abbr = t["team"]["abbreviation"]
    r_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/teams/{tid}/roster"
    data = requests.get(r_url, headers=HEADERS, timeout=20).json()

    for p in data.get("athletes", []):
      name = p.get("displayName", "").strip()
      if not name:
        continue
      pos = p.get("position", {}).get("abbreviation", "M")[0].upper()
      rosters[name.lower()] = {
          "name": name,
          "team": abbr,
          "role": pos_map.get(pos, "C"),
      }
  return rosters


def get_understat_3y():
  now = datetime.now()
  curr_season = now.year if now.month >= 8 else now.year - 1
  seasons = [
      (curr_season, 0.50),
      (curr_season - 1, 0.30),
      (curr_season - 2, 0.20),
  ]
  stats = {}

  for year, weight in seasons:
    players = []
    api_url = f"https://understat.com/getLeagueData/Serie_A/{year}"
    r_api = requests.get(
        api_url,
        headers={
            **HEADERS,
            "Referer": f"https://understat.com/league/Serie_A/{year}",
        },
        timeout=20,
    )

    if r_api.status_code == 200 and "players" in r_api.text:
      players = r_api.json().get("players", [])
    else:
      html_url = f"https://understat.com/league/Serie_A/{year}"
      html = requests.get(html_url, headers=HEADERS, timeout=20).text
      m = re.search(r"playersData\s*=\s*JSON\.parse\('(.+?)'\)", html)
      if m:
        players = json.loads(codecs.decode(m.group(1), "unicode_escape"))

    if not players:
      print(
          f"⚠️ Attenzione: nessun dato recuperato da Understat per la stagione"
          f" {year}."
      )
      continue

    for p in players:
      key = p["player_name"].lower()
      s = stats.setdefault(
          key,
          {
              "name": p["player_name"],
              "team": p["team_title"][:3].upper(),
              "pos": p["position"],
              "w": 0,
              "g": 0,
              "a": 0,
              "xg": 0,
              "xa": 0,
              "apps": 0,
          },
      )
      s["w"] += weight
      s["g"] += float(p["goals"]) * weight
      s["a"] += float(p["assists"]) * weight
      s["xg"] += float(p["xG"]) * weight
      s["xa"] += float(p["xA"]) * weight
      s["apps"] += float(p["games"]) * weight

  return stats


espn = get_espn_rosters()
understat = get_understat_3y()

output = []
for i, (key, e) in enumerate(espn.items(), start=1):
  surname = key.split()[-1]
  u = understat.get(key) or next(
      (v for k, v in understat.items() if surname in k.split()), None
  )

  if u and u["w"] > 0:
    w = u["w"]
    g = round(u["g"] / w, 1)
    a = round(u["a"] / w, 1)
    xg = round(u["xg"] / w, 1)
    xa = round(u["xa"] / w, 1)
    apps = round(u["apps"] / w)
  else:
    g, a, xg, xa, apps = 0.0, 0.0, 0.0, 0.0, 15

  role = e["role"]
  fm = round(
      min(
          8.5,
          max(
              5.4,
              6.0 + (g * 0.08) + (a * 0.04) - (0.3 if role == "P" else 0),
          ),
      ),
      2,
  )

  output.append({
      "id": i,
      "name": e["name"],
      "team": e["team"],
      "role": role,
      "tier": "target",
      "g": g,
      "a": a,
      "xg": xg,
      "xa": xa,
      "apps": apps,
      "fm": fm,
  })

with open("giocatori.json", "w", encoding="utf-8") as f:
  json.dump(output, f, ensure_ascii=False, indent=2)

print(
    f"Aggiornati {len(output)} giocatori da ESPN (statistiche Understat trovate"
    f" per {len(understat)} giocatori)!"
)
