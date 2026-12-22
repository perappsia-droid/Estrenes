"""Validate the weekly catalogue and retain earlier weekly snapshots."""
import datetime
import json
import subprocess
import os
import urllib.error
import urllib.parse
import urllib.request
import unicodedata
from zoneinfo import ZoneInfo
from fetch_tmdb import fetch_json, eligible, tv_details
from pathlib import Path
from ratings import enrich

path = Path("data/estrenos.json")
platforms = {"Netflix", "Movistar Plus+", "Disney+", "Prime Video"}

def validate(catalogue):
    start, end = catalogue["semana"].split(" a ")
    start = datetime.date.fromisoformat(start)
    end = datetime.date.fromisoformat(end)
    if start.weekday() != 0 or end - start != datetime.timedelta(days=6):
        raise ValueError("Invalid week")
    for key in ("series", "cine"):
        if not isinstance(catalogue[key], list):
            raise ValueError("Invalid catalogue")
        for item in catalogue[key]:
            if not isinstance(item["titulo"], str) or not item["titulo"].strip() or item["plataforma"] not in platforms:
                raise ValueError("Invalid title or platform")
    return {key: catalogue[key] for key in ("semana", "series", "cine")}

# Add confirmed subscription catalogue additions from Movie of the Night.
# Do not store raw responses, links, or API keys.
SERVICES = {"netflix": "Netflix", "movistarplus": "Movistar Plus+", "disney": "Disney+", "prime": "Prime Video"}
TZ = ZoneInfo("Europe/Madrid")
PAGE_LIMIT = 15

def week_for(day):
    first = day - datetime.timedelta(days=day.weekday())
    return f"{first.isoformat()} a {(first + datetime.timedelta(days=6)).isoformat()}"

def norm(title):
    return unicodedata.normalize("NFKC", title).casefold().strip()

def add_row(snapshot, field, entry):
    for row in snapshot[field]:
        same_id = row.get("tmdb_id") is not None and row.get("tmdb_id") == entry.get("tmdb_id") and row.get("temporada") == entry.get("temporada")
        if row["plataforma"] == entry["plataforma"] and (same_id or norm(row["titulo"]) == norm(entry["titulo"])):
            if entry.get("alta_catalogo"):
                row["alta_catalogo"] = entry["alta_catalogo"]
            return False
    snapshot[field].append(entry)
    return True

def streaming_changes(api_key, since):
    now = datetime.datetime.now(TZ)
    params = {"country": "es", "catalogs": ",".join(k + ".subscription" for k in SERVICES),
              "change_type": "new", "from": int(since.timestamp()), "to": int(now.timestamp()),
              "output_language": "es", "order_direction": "desc"}
    rows = []
    partial = False
    for kind in ("show", "season"):
        cursor = None
        for _ in range(PAGE_LIMIT):
            query = urllib.parse.urlencode({**params, "item_type": kind, **({"cursor": cursor} if cursor else {})})
            request = urllib.request.Request("https://api.movieofthenight.com/v4/changes?" + query,
                                             headers={"X-API-Key": api_key, "Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=30) as resp:
                response = json.load(resp)
            shows = response["shows"]
            for change in response["changes"]:
                if change.get("changeType") != "new" or change.get("streamingOptionType") != "subscription":
                    continue
                source = SERVICES.get(change.get("service", {}).get("id"))
                show = shows.get(str(change.get("showId")))
                stamp = change.get("timestamp")
                if not source or not show or not isinstance(stamp, (int, float)):
                    continue
                day = datetime.datetime.fromtimestamp(stamp, TZ).date()
                if not since.date() <= day <= now.date():
                    continue
                media = "tv" if show.get("showType") == "series" else "movie" if show.get("showType") == "movie" else None
                ident = str(show.get("tmdbId", "")).split("/")[-1]
                if not media or not ident.isdigit():
                    continue
                if {"documentary", "news", "reality", "talk"} & {g.get("id") for g in show.get("genres", [])}:
                    continue
                season = change.get("season") if kind == "season" else None
                if kind == "season" and (media != "tv" or not isinstance(season, int) or season < 1):
                    continue
                rows.append((day, source, media, int(ident), season))
            if not response["hasMore"]:
                break
            cursor = response.get("nextCursor")
            if not cursor:
                raise ValueError("Missing cursor")
        else:
            partial = True
    return rows, partial

def supplement(current, history, old):
    for snapshot in old:
        target = current if snapshot["semana"] == current["semana"] else history.get(snapshot["semana"])
        if target:
            for field in ("series", "cine"):
                for entry in snapshot[field]:
                    if entry.get("alta_catalogo"):
                        add_row(target, field, entry)
    key = os.environ.get("STREAMING_API_KEY")
    if not key:
        return "missing"
    now = datetime.datetime.now(TZ)
    since = datetime.datetime.combine(now.date() - datetime.timedelta(days=now.weekday()+7), datetime.time.min, TZ)
    try:
        rows, partial = streaming_changes(key, since)
    except urllib.error.HTTPError as error:
        print("Streaming Availability HTTP", error.code, "- TMDB retained")
        return "unavailable"
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError):
        print("Streaming Availability response unavailable - TMDB retained")
        return "unavailable"
    count = 0
    seen = set()
    metadata = {}
    season_events = {(day, platform, media, ident) for day, platform, media, ident, season in rows if season is not None}
    for day, platform, media, ident, season in rows:
        event = (week_for(day), platform, media, ident, season)
        if event in seen or (media == "tv" and season is None and (day, platform, media, ident) in season_events):
            continue
        seen.add(event)
        try:
            if (media, ident) not in metadata:
                metadata[(media, ident)] = tv_details(ident) if media == "tv" else fetch_json(f"/movie/{ident}")
            detail = metadata[(media, ident)]
            check = {**detail, "genre_ids": [g["id"] for g in detail.get("genres", [])]}
            if not eligible(check, media) or detail.get("type") in {"Reality", "Talk Show", "News", "Documentary", "Scripted Reality"}:
                continue
            title = detail.get("name" if media == "tv" else "title")
            if not title:
                continue
        except (RuntimeError, ValueError, KeyError, TypeError):
            partial = True
            continue
        if season is not None:
            title += f" T{season}"
        field = "series" if media == "tv" else "cine"
        entry = {"titulo": title, "plataforma": platform, "media": None, "tmdb_id": ident,
                 "alta_catalogo": day.isoformat()}
        if season is not None:
            entry["temporada"] = season
        week = event[0]
        if week > current["semana"]:
            continue
        target = current if week == current["semana"] else history.setdefault(week, {"semana": week, "series": [], "cine": []})
        count += add_row(target, field, entry)
    print("Streaming Availability:", count, "additional titles;", "partial" if partial else "complete query")
    return "partial" if partial else "ok"

current = validate(json.loads(path.read_text(encoding="utf-8")))
previous = subprocess.run(["git", "show", "HEAD:data/estrenos.json"], capture_output=True, text=True, encoding="utf-8")
history = {}
old_snapshots = []
if previous.returncode == 0:
    old = json.loads(previous.stdout)
    for snapshot in [*old.get("historico", []), old]:
        snapshot = validate(snapshot)
        old_snapshots.append(snapshot)
        if snapshot["semana"] < current["semana"]:
            history[snapshot["semana"]] = snapshot
current["streaming_status"] = supplement(current, history, old_snapshots)
current["historico"] = [history[week] for week in sorted(history)]
enrich([current, *current["historico"]], old_snapshots)
path.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Catalogue validated:", current["semana"], len(current["series"]), "series,", len(current["cine"]), "movies")
