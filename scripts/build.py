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
from ratings import enrich, imdb_id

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
    canonical = {"semana": catalogue["semana"], "series": [], "cine": []}
    for key in ("series", "cine"):
        for item in catalogue[key]:
            add_row(canonical, key, dict(item))
    return canonical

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
        ids = str(row.get("tmdb_id", "")), str(entry.get("tmdb_id", ""))
        # A match by title is safe only when at least one entry lacks an ID.
        same_title = norm(row["titulo"]) == norm(entry["titulo"])
        both_ids = all(i.isdecimal() for i in ids)
        same_season = row.get("temporada") == entry.get("temporada")
        # Legacy titles can already contain the season (e.g. "Blue Lights T4")
        # without an explicit season field. Never combine distinct known seasons.
        legacy_season = not both_ids and same_title and (row.get("temporada") is None or entry.get("temporada") is None)
        same_identity = ids[0] == ids[1] if both_ids else same_title
        if row["plataforma"] == entry["plataforma"] and same_identity and (same_season or legacy_season):
            if not ids[0].isdecimal() and ids[1].isdecimal() and entry.get("notas"):
                if row.get("notas"):
                    row["notas_historicas"] = {**row.get("notas_historicas", {}), **row["notas"]}
                for field_name in ("notas", "media", "ratings_date", "ratings_dates"):
                    if field_name in entry:
                        row[field_name] = entry[field_name]
            elif ids[0].isdecimal() and not ids[1].isdecimal() and entry.get("notas"):
                row["notas_historicas"] = {**row.get("notas_historicas", {}), **entry["notas"]}
            for field_name in ("tmdb_id", "imdb_id", "fecha", "origen", "temporada"):
                if not row.get(field_name) and entry.get(field_name):
                    row[field_name] = entry[field_name]
            if entry.get("alta_catalogo"):
                row["alta_catalogo"] = min(row.get("alta_catalogo") or entry["alta_catalogo"], entry["alta_catalogo"])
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
    successful_pages = 0
    for kind in ("show", "season"):
        cursor = None
        cursors = set()
        for _ in range(PAGE_LIMIT):
            query = urllib.parse.urlencode({**params, "item_type": kind, **({"cursor": cursor} if cursor else {})})
            request = urllib.request.Request("https://api.movieofthenight.com/v4/changes?" + query,
                                             headers={"X-API-Key": api_key, "Accept": "application/json"})
            try:
                with urllib.request.urlopen(request, timeout=30) as resp:
                    response = json.load(resp)
                shows = response["shows"]
                changes = response["changes"]
                has_more = response["hasMore"]
            except urllib.error.HTTPError as error:
                print("Streaming Availability", kind, "HTTP", error.code)
                partial = True
                break
            except (OSError, ValueError, KeyError, TypeError):
                print("Streaming Availability", kind, "page unavailable")
                partial = True
                break
            successful_pages += 1
            for change in changes:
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
                external = imdb_id(show.get("imdbId"))
                if not media or (not ident.isdigit() and not external):
                    continue
                if {"documentary", "news", "reality", "talk"} & {g.get("id") for g in show.get("genres", [])}:
                    continue
                season = change.get("season") if kind == "season" else None
                if kind == "season" and (media != "tv" or not isinstance(season, int) or season < 1):
                    continue
                rows.append((day, source, media, int(ident) if ident.isdigit() else None, season, external))
            if not has_more:
                break
            cursor = response.get("nextCursor")
            if not cursor or cursor in cursors:
                print("Streaming Availability", kind, "invalid pagination cursor")
                partial = True
                break
            cursors.add(cursor)
        else:
            print("Streaming Availability", kind, "page limit reached:", PAGE_LIMIT)
            partial = True
    if not successful_pages:
        raise ValueError("No streaming pages obtained")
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
    # Resolve a title by its exact IMDb ID when the streaming source lacks a TMDB ID.
    resolved = {}
    normalised = []
    for day, platform, media, ident, season, external in rows:
        if ident is None:
            lookup = (media, external)
            if lookup not in resolved:
                try:
                    matches = fetch_json(f"/find/{external}", {"external_source": "imdb_id"})
                    candidates = matches.get("tv_results" if media == "tv" else "movie_results", [])
                    resolved[lookup] = candidates[0]["id"] if len(candidates) == 1 else None
                except (RuntimeError, ValueError, KeyError, TypeError):
                    resolved[lookup] = None
            ident = resolved[lookup]
            if ident is None:
                partial = True
                continue
        normalised.append((day, platform, media, ident, season, external))
    season_events = {(day, platform, media, ident) for day, platform, media, ident, season, external in normalised if season is not None}
    metadata_failures = 0
    for day, platform, media, ident, season, external in sorted(normalised, key=lambda row: row[0]):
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
            metadata_failures += 1
            continue
        if season is not None:
            title += f" T{season}"
        field = "series" if media == "tv" else "cine"
        entry = {"titulo": title, "plataforma": platform, "media": None, "tmdb_id": ident,
                 "alta_catalogo": day.isoformat()}
        if external:
            entry["imdb_id"] = external
        if season is not None:
            entry["temporada"] = season
        week = event[0]
        if week > current["semana"]:
            continue
        target = current if week == current["semana"] else history.setdefault(week, {"semana": week, "series": [], "cine": []})
        count += add_row(target, field, entry)
    print("Streaming Availability:", count, "additional titles;", len(rows), "events;",
          metadata_failures, "metadata failures;", "partial" if partial else "complete query")
    return "partial" if partial else "ok"

def main():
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
    current["ratings_status"] = enrich([current, *current["historico"]], old_snapshots)
    path.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Catalogue validated:", current["semana"], len(current["series"]), "series,", len(current["cine"]), "movies")


if __name__ == "__main__":
    main()

