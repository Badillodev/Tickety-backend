import os
import unittest
import logging
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient
import jwt
from fastapi import HTTPException
from sqlalchemy import BigInteger, create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

with patch.dict(os.environ, {"DATABASE_URL": "sqlite://"}):
    from app import main
    from app.database import Base, get_db
    from app.routers.auth import get_current_user
    from app.services.srv_events import EventService
    import app.models.models as models


@compiles(BigInteger, "sqlite")
def compile_bigint_for_sqlite(type_, compiler, **kwargs):
    return compiler.visit_INTEGER(type_, **kwargs)


class AuthorizationTests(unittest.TestCase):
    def setUp(self):
        logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.Session = sessionmaker(bind=self.engine)
        Base.metadata.create_all(bind=self.engine)
        self.db = self.Session()

        self.owner = models.User(email="owner@example.com", deleted=0)
        self.buyer = models.User(email="buyer@example.com", deleted=0)
        self.other_buyer = models.User(email="other-buyer@example.com", deleted=0)
        self.other_organizer = models.User(email="other-organizer@example.com", deleted=0)
        self.db.add_all([
            self.owner,
            self.buyer,
            self.other_buyer,
            self.other_organizer,
        ])
        self.db.flush()

        self.venue = models.Venues(
            name="Test venue",
            location="Madrid",
            capacity=10,
            seats=10,
            created_by=self.owner.id,
            deleted=0,
        )
        self.db.add(self.venue)
        self.db.flush()
        self.zone = models.VenueZone(
            venue_id=self.venue.id,
            name="Main",
            capacity=10,
            deleted=0,
        )
        self.db.add(self.zone)
        self.db.flush()

        self.event = models.Event(
            title="Test event",
            event_date=datetime.now(timezone.utc),
            location="Madrid",
            venue="Test venue",
            venue_id=self.venue.id,
            event_type=models.EventType.SEATED,
            image="",
            price=Decimal("10.00"),
            sales_active=1,
            created_by=self.owner.id,
            deleted=0,
        )
        self.db.add(self.event)
        self.db.flush()

        self.order = models.Order(
            id=1,
            event_id=self.event.id,
            user_id=self.buyer.id,
            status="paid",
            total_amount=Decimal("10.00"),
        )
        self.db.add(self.order)
        self.db.add(models.Ticket(
            id=1,
            event_id=self.event.id,
            venue_id=self.venue.id,
            user_id=self.buyer.id,
            order_id=self.order.id,
            price=Decimal("10.00"),
            attendee_email=self.buyer.email,
            ticket_code="PAID-TICKET",
            qr_code="paid-qr",
            status=models.TicketStatus.VALID,
            deleted=0,
        ))
        self.db.commit()

        def override_db():
            try:
                yield self.db
            finally:
                pass

        self.app = main.app.app
        self.app.dependency_overrides[get_db] = override_db
        self.current_user = {"id": self.owner.id, "email": self.owner.email}
        self.app.dependency_overrides[get_current_user] = lambda: self.current_user
        self.client = TestClient(main.app)
        self.audit = patch("app.middleware.audit.SessionLocal")
        self.audit.start()

    def tearDown(self):
        self.audit.stop()
        self.client.close()
        self.app.dependency_overrides.clear()
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def select_user(self, user):
        self.current_user = {"id": user.id, "email": user.email}

    def test_anonymous_cannot_use_sensitive_routes(self):
        self.app.dependency_overrides.pop(get_current_user)
        cases = [
            ("post", f"/events/{self.event.id}/pricing-rules", {
                "days_before": 5,
                "price_multiplier": 1.2,
                "description": "Early sale",
            }),
            ("post", f"/venues/{self.venue.id}/seats", {
                "venue_id": self.venue.id,
                "zone_id": self.zone.id,
                "rows": ["A"],
                "seats_per_row": 1,
            }),
            ("post", "/tickets/", {
                "event_id": self.event.id,
                "venue_id": self.venue.id,
                "user_id": self.buyer.id,
                "price": 10,
            }),
            ("get", f"/tickets/event/{self.event.id}", None),
            ("get", "/audit/", None),
        ]

        for method, path, body in cases:
            response = getattr(self.client, method)(path, json=body) if body else getattr(self.client, method)(path)
            self.assertEqual(response.status_code, 401, path)

    def test_only_event_owner_can_manage_rules_and_seats(self):
        rule_body = {
            "days_before": 5,
            "price_multiplier": 1.2,
            "description": "Early sale",
        }
        self.select_user(self.other_organizer)
        denied = self.client.post(f"/events/{self.event.id}/pricing-rules", json=rule_body)
        self.assertEqual(denied.status_code, 403)
        self.select_user(self.buyer)
        denied_buyer = self.client.post(f"/events/{self.event.id}/pricing-rules", json=rule_body)
        self.assertEqual(denied_buyer.status_code, 403)
        with self.assertRaises(HTTPException) as denied_venue:
            EventService(self.db)._validate_seated_venue(
                models.EventType.SEATED,
                int(self.venue.id),
                int(self.other_organizer.id),
            )
        self.assertEqual(denied_venue.exception.status_code, 403)

        self.select_user(self.owner)
        created = self.client.post(f"/events/{self.event.id}/pricing-rules", json=rule_body)
        self.assertEqual(created.status_code, 200)
        rule_id = created.json()["id"]

        self.select_user(self.other_organizer)
        denied = self.client.delete(f"/events/pricing-rules/{rule_id}")
        self.assertEqual(denied.status_code, 403)
        self.select_user(self.buyer)
        denied_buyer = self.client.delete(f"/events/pricing-rules/{rule_id}")
        self.assertEqual(denied_buyer.status_code, 403)

        seat_body = {
            "venue_id": self.venue.id,
            "zone_id": self.zone.id,
            "rows": ["A"],
            "seats_per_row": 1,
        }
        denied = self.client.post(f"/venues/{self.venue.id}/seats", json=seat_body)
        self.assertEqual(denied.status_code, 404)

        self.select_user(self.owner)
        created_seats = self.client.post(f"/venues/{self.venue.id}/seats", json=seat_body)
        self.assertEqual(created_seats.status_code, 200)
        self.assertEqual(len(created_seats.json()), 1)

        self.select_user(self.other_organizer)
        denied = self.client.delete(f"/venues/{self.venue.id}/seats")
        self.assertEqual(denied.status_code, 404)
        self.select_user(self.owner)
        deleted = self.client.delete(f"/venues/{self.venue.id}/seats")
        self.assertEqual(deleted.status_code, 200)

    def test_event_ticket_reads_are_scoped_to_owner_or_buyer(self):
        owner_response = self.client.get(f"/tickets/event/{self.event.id}")
        self.assertEqual(owner_response.status_code, 200)
        self.assertEqual(len(owner_response.json()), 1)

        self.select_user(self.buyer)
        buyer_response = self.client.get(f"/tickets/event_ticket/{self.event.id}")
        self.assertEqual(buyer_response.status_code, 200)
        self.assertEqual([ticket["id"] for ticket in buyer_response.json()], [1])

        self.select_user(self.other_buyer)
        unrelated_buyer = self.client.get(f"/tickets/event_ticket/{self.event.id}")
        self.assertEqual(unrelated_buyer.status_code, 200)
        self.assertEqual(unrelated_buyer.json(), [])
        denied_event_listing = self.client.get(f"/tickets/event/{self.event.id}")
        self.assertEqual(denied_event_listing.status_code, 403)

        self.select_user(self.other_organizer)
        denied_organizer = self.client.get(f"/tickets/event/{self.event.id}")
        self.assertEqual(denied_organizer.status_code, 403)

    def test_ticket_creation_requires_event_ownership(self):
        payload = {
            "event_id": self.event.id,
            "venue_id": self.venue.id,
            "user_id": self.buyer.id,
            "price": 10,
            "buyer_email": self.buyer.email,
        }
        self.select_user(self.other_organizer)
        denied = self.client.post("/tickets/", json=payload)
        self.assertEqual(denied.status_code, 403)

        self.select_user(self.owner)
        created = self.client.post("/tickets/", json=payload)
        self.assertEqual(created.status_code, 200)
        self.assertTrue(created.json()["ticket_code"])

    def test_audit_and_invoice_access_remain_disabled_without_admin_roles(self):
        self.select_user(self.owner)
        self.assertEqual(self.client.get("/audit/").status_code, 403)
        self.assertEqual(self.client.post("/auth/invoice/1/pay").status_code, 403)

    def test_valid_token_is_rejected_when_user_is_deleted(self):
        self.app.dependency_overrides.pop(get_current_user)
        with patch("app.routers.auth.JWT_SECRET", "authorization-test-secret"), patch(
            "app.routers.auth.JWT_ALGORITHM", "HS256"
        ):
            token = jwt.encode(
                {
                    "id": str(self.owner.id),
                    "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
                },
                "authorization-test-secret",
                algorithm="HS256",
            )
            headers = {"Authorization": f"Bearer {token}"}
            active = self.client.get("/auth/me", headers=headers)
            self.assertEqual(active.status_code, 200)

            self.owner.deleted = 1
            self.db.commit()
            deleted = self.client.get("/auth/me", headers=headers)
            self.assertEqual(deleted.status_code, 401)


if __name__ == "__main__":
    unittest.main()
