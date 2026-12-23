"""Public scores only. Never log request URLs or provider responses."""
import datetime
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from http.client import HTTPException

from fetch_tmdb import fetch_json


def score(value, maximum):
    if not re.fullmatch(r"\d+(?:\.\d+)?", str(value)):
        return None
    number = float(value)
    return number if number <= maximum else None


def imdb_id(value):
    return value if re.fullmatch(r"tt[0-9]{7,}", str(value)) else None


def omdb(ident, key):
    query = urllib.parse.urlencode({"i": ident, "apikey": key})
    for attempt in range(2):
        try:
            with urllib.request.urlopen("https://www.omdbapi.com/?" + query, timeout=10) as response:
                data = json.load(response)
            break
        except urllib.error.HTTPError as error:
            # Do not retry quota or authorization failures.
            if error.code not in {500, 502, 503, 504} or attempt == 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 1:
                raise
        time.sleep(1)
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


ERRORS = (RuntimeError, OSError, HTTPException, ValueError, TypeError, KeyError, AttributeError)
LIMITS = {"imdb": 10, "rt": 100, "mc": 100, "tmdb": 10}
EXTERNAL_FIELDS = ("imdb", "rt", "mc")


def cached_info(row):
    """Migrate older snapshots without marking failed providers as fresh."""
    notes = row.get("notas") or {}
    dates = row.get("ratings_dates") or {}
    legacy = row.get("ratings_date", "")
    return {
        "imdb_id": imdb_id(row.get("imdb_id")),
        "notas": {field: score(notes[field], maximum) for field, maximum in LIMITS.items() if field in notes},
        "ratings_dates": {
            "tmdb": dates.get("tmdb", legacy if "tmdb" in notes else ""),
            "omdb": dates.get("omdb", legacy if all(f in notes for f in EXTERNAL_FIELDS) else ""),
        },
    }


def enrich(snapshots, previous):
    key = os.getenv("OMDB_API_KEY")
    cache = {}
    for ref, row in entries(previous):
        new = cached_info(row)
        old = cache.get(ref)
        # Repeated titles across weeks: prefer the newest known values.
        if old is None or max(new["ratings_dates"].values()) >= max(old["ratings_dates"].values()):
            cache[ref] = new
    today = datetime.date.today()
    cutoff = (today - datetime.timedelta(days=6)).isoformat()
    results, external = {}, {}
    failures = 0
    missing_external = 0
    for ref, row in entries(snapshots):
        if ref not in results:
            info = cached_info(row)
            if ref in cache:
                info = cache[ref]
                if not info["imdb_id"]:
                    info["imdb_id"] = imdb_id(row.get("imdb_id"))
            results[ref] = info
            notes, dates = info["notas"], info["ratings_dates"]
            if dates["tmdb"] < cutoff:
                try:
                    media, number = ref
                    detail = fetch_json(f"/{media}/{number}", {"append_to_response": "external_ids"})
                    ident = imdb_id(detail.get("imdb_id") or (detail.get("external_ids") or {}).get("imdb_id"))
                    if ident and ident != info["imdb_id"]:
                        for field in EXTERNAL_FIELDS:
                            notes.pop(field, None)
                        dates["omdb"] = ""
                        info["imdb_id"] = ident
                    value = score(detail.get("vote_average"), 10) if detail.get("vote_count") else None
                    if value is not None or "tmdb" not in notes:
                        notes["tmdb"] = value
                    dates["tmdb"] = today.isoformat()
                except ERRORS:
                    failures += 1
            ident = info["imdb_id"]
            if ident and dates["omdb"] < cutoff:
                if not key:
                    missing_external += 1
                else:
                    try:
                        if ident not in external:
                            # Cache failures too: a repeated IMDb ID must not waste more requests.
                            try:
                                external[ident] = omdb(ident, key)
                            except ERRORS:
                                external[ident] = None
                        if external[ident] is None:
                            failures += 1
                        else:
                            # A temporarily absent score is not a correction.
                            for field, value in external[ident].items():
                                if value is not None or field not in notes:
                                    notes[field] = value
                            dates["omdb"] = today.isoformat()
                    except ERRORS:
                        failures += 1
        info = results[ref]
        row.update(imdb_id=info["imdb_id"], notas=dict(info["notas"]),
                   ratings_dates=dict(info["ratings_dates"]))
        row["ratings_date"] = max(info["ratings_dates"].values())
        notes = row["notas"]
        values = [notes[k] / divisor for k, divisor in (("imdb", 1), ("rt", 10), ("mc", 10), ("tmdb", 1))
                  if notes.get(k) is not None]
        row["media"] = round(sum(values) / len(values), 1) if values else None
    completed = sum(value is not None for value in external.values())
    status = "partial" if failures or missing_external else "ok"
    print("Ratings:", len(results), "titles,", completed, "OMDb responses,", failures,
          "failed provider requests,", missing_external, "pending (OMDb key missing)")
    return status
