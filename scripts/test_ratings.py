import io
import json
import os
import unittest
from unittest.mock import patch

from ratings import enrich, omdb


class RatingsTest(unittest.TestCase):
    @patch("ratings.urllib.request.urlopen")
    def test_external(self, request):
        data = {"Response": "True", "imdbID": "tt1234567", "imdbRating": "8.2",
                "Metascore": "N/A", "Ratings": [{"Source": "Rotten Tomatoes", "Value": "0%"}]}
        request.side_effect = lambda *a, **kw: io.BytesIO(json.dumps(data).encode())
        self.assertEqual(omdb("tt1234567", "test"), {"imdb": 8.2, "rt": 0, "mc": None})
        with self.assertRaises(ValueError):
            omdb("tt7654321", "test")

    @patch.dict(os.environ, OMDB_API_KEY="test")
    @patch("ratings.omdb", return_value={"imdb": 8, "rt": 90, "mc": None})
    @patch("ratings.fetch_json", return_value={"external_ids": {"imdb_id": "tt1234567"},
                                             "vote_average": 7, "vote_count": 1})
    def test_cache(self, fetch, lookup):
        rows = [{"tmdb_id": 1}, {"tmdb_id": 1}]
        snapshots = [{"series": rows, "cine": []}]
        enrich(snapshots, [])
        enrich(snapshots, snapshots)
        self.assertEqual(rows[1]["media"], 8)
        fetch.assert_called_once()
        lookup.assert_called_once_with("tt1234567", "test")
        for row in rows:
            row["ratings_dates"]["omdb"] = "2000-01-01"
        lookup.side_effect = TimeoutError
        self.assertEqual(enrich(snapshots, snapshots), "partial")
        self.assertEqual(rows[0]["notas"]["rt"], 90)
        self.assertEqual(rows[0]["ratings_dates"]["omdb"], "2000-01-01")
        fetch.assert_called_once()
        self.assertEqual(lookup.call_count, 2)

    @patch.dict(os.environ, OMDB_API_KEY="test")
    @patch("ratings.omdb", return_value={"imdb": 8, "rt": None, "mc": 70})
    @patch("ratings.fetch_json", side_effect=RuntimeError)
    def test_external_independent_of_tmdb(self, fetch, lookup):
        row = {"tmdb_id": 1, "imdb_id": "tt1234567", "notas": {"tmdb": 6}}
        snapshots = [{"series": [row], "cine": []}]
        self.assertEqual(enrich(snapshots, []), "partial")
        self.assertEqual(row["media"], 7)
        self.assertEqual(row["ratings_dates"]["tmdb"], "")
        self.assertTrue(row["ratings_dates"]["omdb"])
        lookup.assert_called_once()

    @patch.dict(os.environ, OMDB_API_KEY="")
    @patch("ratings.fetch_json", return_value={"imdb_id": "tt1234567", "vote_average": 9, "vote_count": 1})
    def test_missing_omdb_key_not_fresh(self, fetch):
        row = {"tmdb_id": 1}
        snapshots = [{"series": [], "cine": [row]}]
        self.assertEqual(enrich(snapshots, []), "partial")
        self.assertEqual(row["media"], 9)
        self.assertEqual(row["ratings_dates"]["omdb"], "")



    @patch.dict(os.environ, OMDB_API_KEY="test")
    @patch("ratings.omdb", return_value={"imdb": None, "rt": 0, "mc": None})
    @patch("ratings.fetch_json", return_value={"imdb_id": "tt1234567", "vote_count": 0})
    def test_absence_does_not_replace_previous_values(self, fetch, lookup):
        row = {"tmdb_id": 1, "imdb_id": "tt1234567", "notas": {"imdb": 8, "rt": 90, "mc": 72, "tmdb": 6}}
        snapshots = [{"series": [], "cine": [row]}]
        enrich(snapshots, [])
        self.assertEqual(row["notas"], {"imdb": 8, "rt": 0, "mc": 72, "tmdb": 6})
        self.assertEqual(row["media"], 5.3)

    @patch("ratings.time.sleep")
    @patch("ratings.urllib.request.urlopen")
    def test_transient_omdb_retry(self, request, sleep):
        request.side_effect = [TimeoutError(), io.BytesIO(json.dumps({
            "Response": "True", "imdbID": "tt1234567", "imdbRating": "8.0"
        }).encode())]
        self.assertEqual(omdb("tt1234567", "test")["imdb"], 8)
        self.assertEqual(request.call_count, 2)
