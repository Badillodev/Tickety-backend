import os
import unittest
from io import BytesIO
from unittest.mock import patch

from fastapi.testclient import TestClient
from google.api_core.exceptions import ServiceUnavailable
from PIL import Image

with patch.dict(os.environ, {"DATABASE_URL": "sqlite://"}):
    from app import main
    from app.routers.auth import get_current_user


def image_bytes(image_format="PNG"):
    data = BytesIO()
    Image.new("RGB", (2, 2), "red").save(data, format=image_format)
    return data.getvalue()


class EventImageTests(unittest.TestCase):
    def setUp(self):
        main.app.app.dependency_overrides[get_current_user] = lambda: {"id": 1}
        self.client = TestClient(main.app)
        self.audit = patch("app.middleware.audit.SessionLocal")
        self.audit_session = self.audit.start().return_value

    def tearDown(self):
        main.app.app.dependency_overrides.pop(get_current_user, None)
        self.client.close()
        self.audit.stop()

    @patch("app.services.srv_event_images.storage.Client")
    def test_upload_returns_public_url_and_preserves_binary(self, client_class):
        data = image_bytes()
        blob = client_class.return_value.bucket.return_value.blob.return_value
        response = self.client.post(
            "/events/images", files={"file": ("event.png", data, "image/png")}
        )

        self.assertEqual(response.status_code, 201)
        self.assertRegex(response.json()["url"], r"^https://storage\.googleapis\.com/tickety-images/events/[0-9a-f]{32}\.png$")
        args, kwargs = blob.upload_from_file.call_args
        self.assertEqual(args[0].getvalue(), data)
        self.assertEqual(kwargs["content_type"], "image/png")
        self.assertEqual(kwargs["if_generation_match"], 0)
        self.assertIsNone(self.audit_session.add.call_args.args[0].request_body)

    @patch("app.services.srv_event_images.storage.Client")
    def test_invalid_and_unsupported_images_are_rejected(self, client_class):
        invalid = self.client.post(
            "/events/images", files={"file": ("event.png", b"not an image", "image/png")}
        )
        unsupported = self.client.post(
            "/events/images", files={"file": ("event.bmp", image_bytes("BMP"), "image/bmp")}
        )

        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(unsupported.status_code, 400)
        client_class.assert_not_called()

    @patch("app.services.srv_event_images.storage.Client")
    def test_oversized_image_is_rejected(self, client_class):
        response = self.client.post(
            "/events/images", files={"file": ("event.png", b"x" * (5 * 1024 * 1024 + 1), "image/png")}
        )
        self.assertEqual(response.status_code, 413)
        client_class.assert_not_called()

    @patch("app.services.srv_event_images.storage.Client")
    def test_storage_failure_is_reported(self, client_class):
        blob = client_class.return_value.bucket.return_value.blob.return_value
        blob.upload_from_file.side_effect = ServiceUnavailable("storage unavailable")
        response = self.client.post(
            "/events/images", files={"file": ("event.png", image_bytes(), "image/png")}
        )
        self.assertEqual(response.status_code, 503)

    @patch("app.services.srv_event_images.storage.Client")
    def test_authentication_is_required(self, client_class):
        main.app.app.dependency_overrides.pop(get_current_user)
        response = self.client.post(
            "/events/images", files={"file": ("event.png", image_bytes(), "image/png")}
        )
        self.assertEqual(response.status_code, 401)
        client_class.assert_not_called()


if __name__ == "__main__":
    unittest.main()
