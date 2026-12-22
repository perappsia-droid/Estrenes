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
        rows[1]["ratings_date"] = "2000-01-01"
        lookup.side_effect = TimeoutError
        enrich(snapshots, snapshots)
        self.assertEqual(rows[0]["notas"]["rt"], 90)
