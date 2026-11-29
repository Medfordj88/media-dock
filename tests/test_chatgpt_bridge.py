import unittest
from config import bridge_match, bridge_request, BridgeReview


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.movie = {"id": 771, "mediaType": "movie", "title": "Home Alone",
                      "releaseDate": "1990-11-16"}
        self.row = ["id1", "movie", "Home Alone", "1990", "standard", "", "queued", ""]

    def client(self, state=1):
        calls = []
        def call(method, path, body=None):
            calls.append((method, path, body))
            if path.startswith("/search?"):
                return {"totalPages": 1, "results": [self.movie]}
            if method == "GET":
                return {"mediaInfo": {"status": state}}
            return {"id": 123}
        return call, calls

    def test_exact_match(self):
        self.assertEqual(bridge_match([self.movie], "movie", "Home Alone", 1990)["id"], 771)
        with self.assertRaises(BridgeReview):
            bridge_match([self.movie], "movie", "Home Alone", 1992)
        with self.assertRaises(BridgeReview):
            bridge_match([self.movie, dict(self.movie, id=772)], "movie", "Home Alone", 1990)

    def test_submission(self):
        call, calls = self.client()
        self.assertEqual(bridge_request(self.row, call)[0], "submitted")
        self.assertEqual(calls[-1], ("POST", "/request", {"mediaType": "movie", "mediaId": 771, "is4k": False}))

    def test_existing(self):
        for state, expected in [(2, "duplicate"), (3, "duplicate"), (5, "available")]:
            call, calls = self.client(state)
            self.assertEqual(bridge_request(self.row, call)[0], expected)
            self.assertFalse(any(c[0] == "POST" for c in calls))

    def test_partial_and_bad_type(self):
        call, calls = self.client(4)
        with self.assertRaises(BridgeReview):
            bridge_request(self.row, call)
        with self.assertRaises(BridgeReview):
            bridge_request(["id", "shell", "test", "1990", "", "", "queued", ""], call)
        self.assertFalse(any(c[0] == "POST" for c in calls))

    def test_tv_all_seasons(self):
        calls = []
        def call(method, path, body=None):
            calls.append((method, path, body))
            if path.startswith("/search"):
                return {"results": [{"id": 100, "mediaType": "tv", "name": "Example", "firstAirDate": "1998-01-01"}]}
            if method == "GET":
                return {"mediaInfo": None}
            return {"id": 1}
        row = ["id", "tv", "Example", "1998", "4k", "all", "queued", ""]
        self.assertEqual(bridge_request(row, call)[0], "submitted")
        self.assertEqual(calls[-1][2], {"mediaType": "tv", "mediaId": 100, "is4k": True, "seasons": "all"})
