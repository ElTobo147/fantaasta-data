import codecs
from datetime import datetime
import json
import re
import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
}


def extract_espn_stat(athlete, names):
  cats = athlete.get("statistics", {}).get("splits", {}).get("categories", [])
  for c in cats:
    for s in c.get("stats", []):
      if s.get("name") in names:
        try:
          return float(s.get("value", 0))
        except (TypeError, ValueError):
          return 0.0
  return 0.0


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
          "g": extract_espn_stat(p, ["totalGoals", "goals"]),
          "a": extract_espn_stat(p, ["goalAssists", "assists"]),
          "apps": extract_espn_stat(p, ["appearances", "gamesPlayed"]),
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
  session = requests.Session()
  session.headers.update(HEADERS)

  for year, weight in seasons:
    players = []
    page_url = f"https://understat.com/league/Serie_A/{year}"
    api_url = f"https://understat.com/getLeagueData/Serie_A/{year}"

    try:
      # 1. Visita la pagina per ottenere i cookie di sessione
      r_page = session.get(page_url, timeout=20)
      # 2. Chiama l'endpoint JSON con i cookie attivi
      r_api = session.get(
          api_url,
          headers={
              "X-Requested-With": "XMLHttpRequest",
              "Referer": page_url,
              "Accept": "application/json, text/javascript, */*; q=0.01",
          },
          timeout=20,
      )
      if r_api.status_code == 200 and "players" in r_api.text:
        players = r_api.json().get("players", [])
      else:
        m = re.search(r"playersData\s*=\s*JSON\.parse\('(.+?)'\)", r_page.text)
        if m:
          players = json.loads(codecs.decode(m.group(1), "unicode_escape"))
    except Exception as ex:
      print(f"Errore Understat {year}: {ex}")

    print(f"Stagione {year}: trovati {len(players)} giocatori su Understat")
    for p in players:
      key = p["player_name"].lower()
      s = stats.setdefault(
          key,
          {"w": 0, "g": 0, "a": 0, "xg": 0, "xa": 0, "apps": 0},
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
    g = round(e["g"], 1)
    a = round(e["a"], 1)
    xg = round(g * 0.9, 1)
    xa = round(a * 0.9, 1)
    apps = round(e["apps"]) if e["apps"] > 0 else 10

  role = e["role"]
  fm = round(
      min(
          8.5,
          max(
              5.4,
              6.0
              + (g * 0.12)
              + (a * 0.06)
              + (0.01 * apps)
              - (0.2 if role == "P" else 0),
          ),
      ),
      2,
  )

  # Calcolo prezzo medio d'asta realistico (base 500 cr)
  score = max(0.0, (fm - 5.8)) ** 2.2
  role_mult = {"A": 22.0, "C": 11.5, "D": 7.5, "P": 9.0}.get(role, 8.0)
  avg_price = max(1, min(160, round(1 + score * role_mult)))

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
      "avg_price": avg_price,
  })

with open("giocatori.json", "w", encoding="utf-8") as f:
  json.dump(output, f, ensure_ascii=False, indent=2)

print(
    f"ESPN: {len(espn)} | Understat: {len(understat)} | Salvati: {len(output)}"
)
