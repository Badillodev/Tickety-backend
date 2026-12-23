import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

with patch.dict(os.environ, {"DATABASE_URL": "sqlite://"}):
    from app import main
    from app.database import get_db


class DatabaseHealthTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.initialized = main._tables_initialized

    def tearDown(self):
        main._tables_initialized = self.initialized
        self.client.close()

    def test_available_database_is_not_audited(self):
        with patch("app.middleware.audit.SessionLocal", side_effect=AssertionError("health check was audited")):
            response = self.client.get("/health/database")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_failed_initialization_is_retried_after_recovery(self):
        main._tables_initialized = False
        error = OperationalError("connect", {}, Exception("database unavailable"))
        with patch.object(main.Base.metadata, "create_all", side_effect=[error, None]) as create_all:
            unavailable = self.client.get("/health/database")
            recovered = self.client.get("/health/database")

        self.assertEqual(unavailable.status_code, 503)
        self.assertEqual(unavailable.json(), {"status": "unavailable"})
        self.assertEqual(recovered.status_code, 200)
        self.assertEqual(create_all.call_count, 2)

    def test_existing_database_connection_failure_returns_503(self):
        main._tables_initialized = True
        error = OperationalError("connect", {}, Exception("database unavailable"))
        with patch.object(main.engine, "connect", side_effect=error):
            response = self.client.get("/health/database")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})

    def test_preflight_succeeds_without_database_access(self):
        with patch("app.middleware.audit.SessionLocal", side_effect=AssertionError("preflight was audited")):
            response = self.client.options(
                "/events?skip=0&limit=10",
                headers={
                    "Origin": "https://tickety-493223.ew.r.appspot.com",
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "content-type",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            "https://tickety-493223.ew.r.appspot.com",
        )

    def test_unavailable_health_response_includes_cors_headers(self):
        error = OperationalError("connect", {}, Exception("database unavailable"))
        with patch.object(main.engine, "connect", side_effect=error):
            response = self.client.get(
                "/health/database",
                headers={"Origin": "https://tickety-493223.ew.r.appspot.com"},
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            "https://tickety-493223.ew.r.appspot.com",
        )

    def test_unhandled_error_includes_cors_headers(self):
        def fail_database():
            raise RuntimeError("simulated failure")

        main.app.app.dependency_overrides[get_db] = fail_database
        try:
            with TestClient(main.app, raise_server_exceptions=False) as client:
                response = client.get(
                    "/events",
                    headers={"Origin": "https://tickety-493223.ew.r.appspot.com"},
                )
        finally:
            del main.app.app.dependency_overrides[get_db]

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            "https://tickety-493223.ew.r.appspot.com",
        )


if __name__ == "__main__":
    unittest.main()
