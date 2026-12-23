from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from sqlalchemy.orm import Session
import jwt
import stripe

import app.models.models as models
import app.schemas.auth as schemas
from app.config import GOOGLE_CLIENT_ID, JWT_SECRET, JWT_ALGORITHM, FRONTEND_URL, STRIPE_SECRET_KEY

stripe.api_key = STRIPE_SECRET_KEY


class AuthService:
    def __init__(self, db: Session):
        self.db = db

    def _create_jwt(self, user: dict) -> str:
        payload = {
            "id": str(user["id"]),
            "email": user["email"],
            "name": user.get("name"),
            "picture": user.get("picture"),
            "is_company": user.get("is_company"),
            "exp": datetime.utcnow() + timedelta(days=7),
        }
        return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

    def _get_user_by_email(self, email: str) -> Optional[models.User]:
        return self.db.query(models.User).filter(models.User.email == email).first()

    def _get_user_by_id(self, user_id: int) -> models.User:
        user = self.db.query(models.User).filter(models.User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return user

    def google_login(self, token: str):
        try:
            idinfo = id_token.verify_oauth2_token(
                token,
                google_requests.Request(),
                GOOGLE_CLIENT_ID
            )

            email = idinfo["email"]
            user_db = self._get_user_by_email(email)

            if not user_db:
                full_name = idinfo.get("name", "")
                first_name = idinfo.get("given_name") or full_name.split(" ")[0]
                last_name = idinfo.get("family_name") or " ".join(full_name.split(" ")[1:])

                user_db = models.User(
                    email=email,
                    first_name=first_name,
                    last_name1=last_name,
                    google_id=idinfo["sub"],
                    picture=idinfo.get("picture")
                )

                self.db.add(user_db)
                self.db.commit()
                self.db.refresh(user_db)

            jwt_token = self._create_jwt({
                "id": user_db.id,
                "email": user_db.email,
                "name": user_db.first_name,
                "picture": user_db.picture,
                "is_company": user_db.is_company,
            })

            return {
                "access_token": jwt_token,
                "token_type": "bearer",
                "user": {
                    "id": user_db.id,
                    "email": user_db.email,
                    "name": user_db.first_name,
                    "is_company": user_db.is_company,
                    "picture": idinfo.get("picture")
                }
            }

        except Exception as e:
            raise HTTPException(status_code=401, detail="Invalid Google token")

    def get_me(self, user_id: int):
        db_user = self._get_user_by_id(user_id)
        active_subscription = (
            self.db.query(models.UserSubscription)
            .filter(models.UserSubscription.user_id == db_user.id, models.UserSubscription.status == "active")
            .first()
        )

        return {
            "id": db_user.id,
            "email": db_user.email,
            "name": db_user.first_name,
            "surname": db_user.last_name1,
            "company": db_user.company,
            "address": db_user.adress,
            "phone": db_user.phone,
            "facebook": db_user.facebook,
            "instagram": db_user.instagram,
            "is_company": db_user.is_company,
            "type": "company" if active_subscription else "customer",
            "created_at": db_user.created_at,
            "subscription": {
                "id": active_subscription.id if active_subscription else None,
                "subscription_id": active_subscription.subscription_id if active_subscription else None,
                "status": active_subscription.status if active_subscription else None,
                "start_date": active_subscription.start_date if active_subscription else None,
                "end_date": active_subscription.end_date if active_subscription else None,
                "billing_day": active_subscription.billing_day if active_subscription else None,
                "current_subscription_name": (
                    active_subscription.subscription.name
                    if active_subscription and active_subscription.subscription
                    else None
                ),
                "next_subscription": (
                    {
                        "id": active_subscription.next_subscription.id,
                        "name": active_subscription.next_subscription.name,
                        "price": active_subscription.next_subscription.price
                    }
                    if active_subscription and active_subscription.next_subscription
                    else None
                ),
                "change_at": active_subscription.change_at if active_subscription else None,
            }
        }

    def update_me(self, user_id: int, data: schemas.UpdateUserRequest):
        db_user = self._get_user_by_id(user_id)

        if data.name is not None:
            db_user.first_name = data.name
        if data.surname is not None:
            db_user.last_name1 = data.surname
        if data.company is not None:
            db_user.company = data.company
        if data.address is not None:
            db_user.adress = data.address
        if data.phone is not None:
            db_user.phone = data.phone
        if data.facebook is not None:
            db_user.facebook = data.facebook
        if data.instagram is not None:
            db_user.instagram = data.instagram
        if data.is_company is not None:
            db_user.is_company = 1 if data.is_company else 0

        self.db.commit()
        self.db.refresh(db_user)

        return {"ok": True}

    def get_subscriptions(self):
        return self.db.query(models.Subscription).all()

    def activate_subscription(self, user_id: int, subscription_id: int):
        db_user = self._get_user_by_id(user_id)
        current = (
            self.db.query(models.UserSubscription)
            .filter(models.UserSubscription.user_id == db_user.id, models.UserSubscription.status == "active")
            .first()
        )

        if not current:
            new_sub = models.UserSubscription(
                user_id=db_user.id,
                subscription_id=subscription_id,
                start_date=datetime.utcnow(),
                status="active",
                billing_day=datetime.utcnow().day
            )
            self.db.add(new_sub)
            self.db.commit()
            return {"ok": True, "type": "new", "subscription_id": subscription_id}

        if current.subscription_id == subscription_id:
            return {"ok": True, "type": "no_change", "subscription_id": subscription_id}

        if current.subscription_id == 1:
            current.subscription_id = subscription_id
            current.next_subscription_id = None
            current.change_at = None
            self.db.commit()
            return {"ok": True, "type": "immediate", "from": 1, "to": subscription_id}

        current.next_subscription_id = subscription_id
        today = datetime.utcnow()
        try:
            next_billing_date = today.replace(day=current.billing_day)
            if today.day >= current.billing_day:
                next_billing_date = (today + timedelta(days=30)).replace(day=current.billing_day)
        except ValueError:
            next_billing_date = today + timedelta(days=30)

        current.change_at = next_billing_date
        self.db.commit()
        return {"ok": True, "type": "scheduled", "change_at": current.change_at, "from": current.subscription_id, "to": subscription_id}

    def cancel_subscription(self, user_id: int):
        sub = (
            self.db.query(models.UserSubscription)
            .filter(models.UserSubscription.user_id == user_id, models.UserSubscription.status == "active")
            .first()
        )
        if sub:
            sub.status = "cancelled"
            self.db.commit()
        return {"ok": True}

    def pay_invoice(self, invoice_id: int):
        invoice = self.db.query(models.Invoice).filter(models.Invoice.id == invoice_id).first()
        if not invoice:
            raise HTTPException(404, "Invoice not found")
        invoice.status = "paid"
        self.db.commit()
        return {"ok": True}

    def connect_stripe(self, user_id: int):
        if not stripe.api_key:
            raise HTTPException(status_code=500, detail="STRIPE_SECRET_KEY not configured")
        if not FRONTEND_URL:
            raise HTTPException(status_code=500, detail="FRONTEND_URL not configured")

        current_user = self._get_user_by_id(user_id)

        if current_user.stripe_account_id:
            account_link = stripe.AccountLink.create(
                account=current_user.stripe_account_id,
                refresh_url=f"{FRONTEND_URL}",
                return_url=f"{FRONTEND_URL}",
                type="account_onboarding",
            )
            return {"url": account_link.url, "existing_account": True}

        account = stripe.Account.create(
            type="express",
            country="ES",
            email=current_user.email,
            capabilities={
                "card_payments": {"requested": True},
                "transfers": {"requested": True},
            },
        )

        current_user.stripe_account_id = account.id
        current_user.connected_stripe_at = datetime.now(timezone.utc)
        current_user.disconnected_stripe_at = None
        self.db.commit()
        self.db.refresh(current_user)

        account_link = stripe.AccountLink.create(
            account=account.id,
            refresh_url=f"{FRONTEND_URL}",
            return_url=f"{FRONTEND_URL}",
            type="account_onboarding",
        )

        return {"url": account_link.url, "existing_account": False, "stripe_account_id": account.id}

    def get_stripe_status(self, user_id: int):
        current_user = self._get_user_by_id(user_id)

        if not current_user.stripe_account_id:
            return {"connected": False}

        try:
            account = stripe.Account.retrieve(current_user.stripe_account_id)
        except stripe.InvalidRequestError:
            current_user.stripe_account_id = None
            self.db.commit()
            return {"connected": False}

        balance = stripe.Balance.retrieve(stripe_account=current_user.stripe_account_id)
        available_balance = sum(item.amount for item in balance.available) / 100
        pending_balance = sum(item.amount for item in balance.pending) / 100

        thirty_days_ago = int((datetime.utcnow() - timedelta(days=30)).timestamp())
        transactions = stripe.BalanceTransaction.list(
            limit=100,
            created={"gte": thirty_days_ago},
            stripe_account=current_user.stripe_account_id
        )
        total_received_month = 0
        payments_count = 0
        for tx in transactions.auto_paging_iter():
            if tx.type == "charge":
                total_received_month += tx.amount
                payments_count += 1

        payouts = stripe.Payout.list(limit=1, stripe_account=current_user.stripe_account_id)
        next_payout = payouts.data[0].amount / 100 if payouts.data else 0

        return {
            "connected": True,
            "account_id": account.id,
            "email": account.email,
            "details_submitted": account.details_submitted,
            "charges_enabled": account.charges_enabled,
            "payouts_enabled": account.payouts_enabled,
            "available_balance": available_balance,
            "pending_balance": pending_balance,
            "total_received_month": total_received_month,
            "payments_count": payments_count,
            "next_payout": next_payout,
            "currency": "EUR"
        }

    def disconnect_stripe(self, user_id: int):
        current_user = self._get_user_by_id(user_id)
        if not current_user.stripe_account_id:
            return {"message": "No Stripe account to disconnect"}

        current_user.stripe_account_id = None
        current_user.disconnected_stripe_at = datetime.now(timezone.utc)
        self.db.commit()
        return {"message": "Stripe disconnected successfully", "connected": False}

    def process_subscription_changes(self):
        now = datetime.utcnow()
        subs = self.db.query(models.UserSubscription).filter(
            models.UserSubscription.status == "active",
            models.UserSubscription.change_at != None,
            models.UserSubscription.change_at <= now
        ).all()
        for sub in subs:
            sub.subscription_id = sub.next_subscription_id
            sub.next_subscription_id = None
            sub.change_at = None
            self._create_invoice(sub)
        self.db.commit()

    def _create_invoice(self, user_sub: models.UserSubscription):
        subscription = self.db.query(models.Subscription).filter(models.Subscription.id == user_sub.subscription_id).first()
        invoice = models.Invoice(
            user_id=user_sub.user_id,
            user_subscription_id=user_sub.id,
            amount=subscription.price,
            currency="EUR",
            period_start=datetime.utcnow().date(),
            period_end=(datetime.utcnow() + timedelta(days=30)).date(),
            status="pending"
        )
        self.db.add(invoice)
        self.db.commit()
