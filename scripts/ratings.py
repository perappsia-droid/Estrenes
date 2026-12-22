"""Public scores only. Never log request URLs or provider responses."""
import datetime
import json
import os
import re
import urllib.parse
import urllib.request
from http.client import HTTPException

from fetch_tmdb import fetch_json


def score(value, maximum):
    if not re.fullmatch(r"\d+(?:\.\d+)?", str(value)):
        return None
    number = float(value)
    return number if number <= maximum else None


def omdb(ident, key):
    query = urllib.parse.urlencode({"i": ident, "apikey": key})
    with urllib.request.urlopen("https://www.omdbapi.com/?" + query, timeout=10) as response:
        data = json.load(response)
    if data.get("Response") != "True" or data.get("imdbID") != ident:
        raise ValueError("OMDb unavailable")
    ratings = {r["Source"]: r["Value"] for r in data.get("Ratings") or []}
    return {
        "imdb": score(data.get("imdbRating"), 10) if data.get("imdbRating") not in (None, "N/A")
                else score(ratings.get("Internet Movie Database", "").removesuffix("/10"), 10),
        "rt": score(ratings.get("Rotten Tomatoes", "").removesuffix("%"), 100),
        "mc": score(data.get("Metascore"), 100) if data.get("Metascore") not in (None, "N/A")
              else score(ratings.get("Metacritic", "").removesuffix("/100"), 100),
    }


def entries(snapshots):
    for snapshot in snapshots:
        for field, media in (("series", "tv"), ("cine", "movie")):
            for row in snapshot[field]:
                ident = str(row.get("tmdb_id"))
                if ident.isdecimal():
                    yield (media, ident), row


def enrich(snapshots, previous):
    key = os.getenv("OMDB_API_KEY")
    cache = {ref: row for ref, row in entries(previous)}
    today = datetime.date.today()
    cutoff = (today - datetime.timedelta(days=6)).isoformat()
    results = {}
    external = {}
    failures = 0
    for ref, row in entries(snapshots):
        if ref not in results:
            old = cache.get(ref, {})
            info = {k: old[k] for k in ("imdb_id", "notas", "ratings_date") if k in old}
            results[ref] = info
            if info.get("ratings_date", "") < cutoff:
                try:
                    media, number = ref
                    detail = fetch_json(f"/{media}/{number}", {"append_to_response": "external_ids"})
                    ident = detail.get("imdb_id") or (detail.get("external_ids") or {}).get("imdb_id")
                    if not re.fullmatch(r"tt[0-9]{7,}", str(ident)):
                        ident = None
                    notes = dict(info.get("notas", {})) if ident == info.get("imdb_id") else {}
                    notes["tmdb"] = score(detail.get("vote_average"), 10) if detail.get("vote_count") else None
                    info.update(imdb_id=ident, notas=notes)
                    if ident:
                        if not key:
                            raise ValueError("Missing OMDb key")
                        if ident not in external:
                            external[ident] = omdb(ident, key)
                        notes.update(external[ident])
                    info["ratings_date"] = today.isoformat()
                except (RuntimeError, OSError, HTTPException, ValueError, TypeError, KeyError, AttributeError):
                    failures += 1
        row.update(results[ref])
        notes = row.get("notas", {})
        values = [notes[k] / divisor for k, divisor in (("imdb", 1), ("rt", 10), ("mc", 10), ("tmdb", 1))
                  if notes.get(k) is not None]
        row["media"] = round(sum(values) / len(values), 1) if values else None
    print("Ratings:", len(results), "titles,", len(external), "OMDb responses,", failures, "partial updates")
