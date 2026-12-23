import datetime
import io
import json
import os
import unittest
from unittest.mock import patch

from build import add_row, streaming_changes, supplement, validate, week_for, TZ


class CatalogueTest(unittest.TestCase):
    def test_same_id_with_different_title_and_number_type(self):
        snapshot = {"cine": [{"titulo": "Old", "plataforma": "Netflix", "tmdb_id": 1}]}
        new = {"titulo": "New", "plataforma": "Netflix", "tmdb_id": "1", "alta_catalogo": "2026-12-22"}
        self.assertFalse(add_row(snapshot, "cine", new))
        self.assertEqual(snapshot["cine"][0]["alta_catalogo"], "2026-12-22")
        self.assertEqual(len(snapshot["cine"]), 1)

    def test_same_title_distinct_ids_and_seasons(self):
        base = {"titulo": "Title", "plataforma": "Netflix", "tmdb_id": 1, "temporada": 1}
        snapshot = {"series": [base]}
        self.assertTrue(add_row(snapshot, "series", {**base, "tmdb_id": 2}))
        self.assertTrue(add_row(snapshot, "series", {**base, "temporada": 2}))
        self.assertTrue(add_row(snapshot, "series", {**base, "plataforma": "Disney+"}))
        self.assertEqual(len(snapshot["series"]), 4)

    def test_legacy_season_merges_without_losing_old_score(self):
        old = {"titulo": "Blue Lights T4", "plataforma": "Movistar Plus+", "notas": {"rt": 89}, "media": 8.9}
        new = {**old, "tmdb_id": 10, "temporada": 4, "notas": {"tmdb": 7.6, "imdb": 8.2, "rt": None}, "media": 7.9}
        for rows in ([old, new], [new, old]):
            clean = validate({"semana": "2026-12-14 a 2026-12-20", "series": rows, "cine": []})
            self.assertEqual(len(clean["series"]), 1)
            row = clean["series"][0]
            self.assertEqual(row["tmdb_id"], 10)
            self.assertEqual(row["temporada"], 4)
            self.assertEqual(row["media"], 7.9)
            self.assertEqual(row["notas_historicas"], {"rt": 89})

    @patch("build.urllib.request.urlopen")
    def test_partial_pages_retained(self, request):
        now = datetime.datetime.now(TZ)
        since = now - datetime.timedelta(days=1)
        data = {"shows": {"5": {"showType": "movie", "tmdbId": "movie/3", "imdbId": "tt1234567"}},
                "changes": [{"changeType": "new", "streamingOptionType": "subscription",
                             "service": {"id": "netflix"}, "showId": "5", "timestamp": int(now.timestamp())}],
                "hasMore": True, "nextCursor": "next"}
        request.side_effect = [io.BytesIO(json.dumps(data).encode()), TimeoutError(), TimeoutError()]
        rows, partial = streaming_changes("key", since)
        self.assertTrue(partial)
        self.assertEqual(rows, [(now.date(), "Netflix", "movie", 3, None, "tt1234567")])

    @patch.dict(os.environ, STREAMING_API_KEY="test")
    @patch("build.fetch_json")
    @patch("build.streaming_changes")
    def test_missing_tmdb_id_resolved_by_imdb(self, changes, fetch):
        today = datetime.datetime.now(TZ).date()
        changes.return_value = ([(today, "Netflix", "movie", None, None, "tt1234567")], False)
        fetch.side_effect = [{"movie_results": [{"id": 8}]}, {"title": "Title", "genres": []}]
        snapshot = {"semana": week_for(today), "cine": [], "series": []}
        self.assertEqual(supplement(snapshot, {}, []), "ok")
        self.assertEqual(snapshot["cine"][0]["tmdb_id"], 8)
        self.assertEqual(snapshot["cine"][0]["imdb_id"], "tt1234567")

