import datetime
import json
import os
import urllib.request
import urllib.parse
from pathlib import Path

API_KEY = os.environ["TMDB_API_KEY"]
BASE = "https://api.themoviedb.org/3"

# Plataformes a Espanya (verifica els IDs amb /watch/providers/{movie,tv}?watch_region=ES)
PROVIDERS = {
    "Netflix": 8,
    "Movistar Plus+": 149,
    "Disney+": 337,
    "Prime Video": 119,
}

today = datetime.date.today()
monday = today - datetime.timedelta(days=today.weekday())
sunday = monday + datetime.timedelta(days=6)


def fetch_json(path, params):
    q = urllib.parse.urlencode({"api_key": API_KEY, "language": "es-ES", **params})
    url = f"{BASE}{path}?{q}"
    with urllib.request.urlopen(url, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def collect(media_type, date_from_key, date_to_key, without_genres):
    items = []
    for name, pid in PROVIDERS.items():
        data = fetch_json(
            f"/discover/{media_type}",
            {
                "watch_region": "ES",
                "with_watch_providers": str(pid),
                "with_watch_monetization_types": "flatrate",
                date_from_key: monday.isoformat(),
                date_to_key: sunday.isoformat(),
                "without_genres": without_genres,
                "sort_by": "popularity.desc",
            },
        )
        for row in data.get("results", [])[:8]:
            title = row.get("name") if media_type == "tv" else row.get("title")
            if not title:
                continue
            items.append({
                "titulo": title,
                "plataforma": name,
                "media": None,
            })
    return items


series = collect("tv", "first_air_date.gte", "first_air_date.lte", "99,10762")
cine = collect("movie", "primary_release_date.gte", "primary_release_date.lte", "99,10751")

payload = {
    "semana": f"{monday.isoformat()} a {sunday.isoformat()}",
    "series": series,
    "cine": cine,
}

Path("data").mkdir(exist_ok=True)
Path("data/estrenos.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=2),
    encoding="utf-8",
)
print(f"OK: {len(series)} series i {len(cine)} pel·lícules ({payload['semana']})")
