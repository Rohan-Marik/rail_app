import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import main


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        main.SHARES.clear()

    def test_health_and_homepage_are_available(self):
        health = self.client.get("/api/v1/health")
        homepage = self.client.get("/")

        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["status"], "ok")
        self.assertEqual(homepage.status_code, 200)
        self.assertIn("RailGaadi", homepage.text)

    def test_search_trims_query(self):
        with patch.object(main, "search_trains", new_callable=AsyncMock) as search:
            search.return_value = [{"trainNumber": "12301"}]
            response = self.client.get("/api/v1/trains/search", params={"q": "  rajdhani  "})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [{"trainNumber": "12301"}])
        search.assert_awaited_once_with("rajdhani")

    def test_blank_search_is_rejected(self):
        response = self.client.get("/api/v1/trains/search", params={"q": "   "})

        self.assertEqual(response.status_code, 422)

    def test_live_status_rejects_invalid_date_before_provider_call(self):
        with patch.object(main, "get_train_live", new_callable=AsyncMock) as get_live:
            response = self.client.get(
                "/api/v1/trains/12301/live",
                params={"date": "not-a-date"},
            )

        self.assertEqual(response.status_code, 422)
        get_live.assert_not_awaited()

    def test_weather_rejects_out_of_range_coordinates(self):
        with patch.object(main, "get_weather_by_coords", new_callable=AsyncMock) as get_weather:
            response = self.client.get(
                "/api/v1/weather/coordinates",
                params={"lat": 91, "lon": 0},
            )

        self.assertEqual(response.status_code, 422)
        get_weather.assert_not_awaited()

    def test_share_creation_and_retrieval(self):
        live_data = {"status": {"trainNumber": "12301"}, "route": {"stations": []}}
        with patch.object(main, "get_train_live", new_callable=AsyncMock) as get_live:
            get_live.return_value = live_data
            created = self.client.post(
                "/api/v1/shares",
                json={"trainNumber": " 12301 ", "journeyDate": "2026-12-08"},
            )
            self.assertEqual(created.status_code, 200)
            share = created.json()["data"]

            retrieved = self.client.get(f"/api/v1/shares/{share['shareId']}")

        self.assertEqual(share["trainNumber"], "12301")
        self.assertEqual(retrieved.status_code, 200)
        self.assertEqual(retrieved.json()["data"]["live"], live_data)
        get_live.assert_awaited_once_with("12301", "2026-12-08")


if __name__ == "__main__":
    unittest.main()
