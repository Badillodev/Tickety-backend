from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import and_
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

import app.models.models as models
import app.schemas.orders as schemas
from app.config import (
    ENVIRONMENT,
    STRIPE_CURRENCY,
    STRIPE_DEVELOPMENT_PRICE,
    STRIPE_PLATFORM_FEE_PERCENT,
    STRIPE_PUBLISHABLE_KEY,
    STRIPE_SECRET_KEY,
)
import stripe

stripe.api_key = STRIPE_SECRET_KEY


class OrderService:
    def __init__(self, db: Session):
        self.db = db

    def get_stripe_config(self):
        if not STRIPE_PUBLISHABLE_KEY:
            raise HTTPException(503, "La clave pública de Stripe no está configurada")
        return {"publishable_key": STRIPE_PUBLISHABLE_KEY}

    def _get_user(self, user_id: int) -> models.User:
        user = self.db.query(models.User).filter(models.User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")
        return user

    def _get_event(self, event_id: int) -> models.Event:
        event = self.db.query(models.Event).filter(models.Event.id == event_id).first()
        if not event:
            raise HTTPException(status_code=404, detail="Evento no encontrado")
        return event

    def _get_organizer_stripe_account_id(self, order: models.Order) -> str:
        organizer = self.db.query(models.User).filter(
            models.User.id == order.event.created_by,
            models.User.deleted == 0
        ).first()
        if not organizer:
            raise HTTPException(409, "No se encontró el organizador del evento")
        if not organizer.stripe_account_id:
            raise HTTPException(
                409,
                "El organizador debe conectar su cuenta de Stripe antes de recibir pagos"
            )
        return organizer.stripe_account_id

    def _platform_fee_amount(self, amount_in_cents: int) -> int:
        return int(
            (
                Decimal(amount_in_cents)
                * STRIPE_PLATFORM_FEE_PERCENT
                / Decimal('100')
            ).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
        )

    def _get_zone_price(self, event_id: int, zone_id: int, default_price: float) -> float:
        pricing = self.db.query(models.TicketZonePricing).filter(
            models.TicketZonePricing.event_id == event_id,
            models.TicketZonePricing.zone_id == zone_id
        ).first()
        return float(pricing.price) if pricing else default_price

    def _get_pack_price(self, event_id: int, pack_id: int, default_price: float) -> float:
        pack_pricing = self.db.query(models.TicketPack).filter(
            models.TicketPack.event_id == event_id,
            models.TicketPack.id == pack_id
        ).first()
        return float(pack_pricing.price) if pack_pricing else default_price

    def create_order(self, payload: schemas.OrderRequest, user_id: int):
        db_user = self._get_user(user_id)
        event = self._get_event(payload.event_id)

        if not event.sales_active:
            raise HTTPException(status_code=400, detail="Ventas desactivadas")

        total = 0
        order = models.Order(
            event_id=event.id,
            user_id=db_user.id,
            status="pending",
            total_amount=0
        )

        self.db.add(order)
        self.db.flush()

        def get_zone_price(event_id: int, zone_id: int):
            return self._get_zone_price(event_id, zone_id, float(event.price or 0))

        def get_packs_price(event_id: int, pack_id: int):
            return self._get_pack_price(event_id, pack_id, float(event.price or 0))

        try:
            if event.event_type == models.EventType.SEATED:
                selected_seats = payload.selected_seats or []

                if len(selected_seats) != payload.quantity:
                    raise HTTPException(status_code=400, detail="Cantidad de asientos inválida")

                seat_ids = [s.seat_id for s in selected_seats]
                event_seats = (
                    self.db.query(models.EventSeat)
                    .filter(
                        models.EventSeat.event_id == event.id,
                        models.EventSeat.seat_id.in_(seat_ids)
                    )
                    .with_for_update()
                    .all()
                )

                if len(event_seats) != len(seat_ids):
                    raise HTTPException(status_code=400, detail="Asientos inválidos")

                for es in event_seats:
                    if es.status != models.SeatStatus.AVAILABLE:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Asiento {es.seat_id} no disponible"
                        )

                    seat = self.db.query(models.Seat).filter(models.Seat.id == es.seat_id).first()
                    price = get_zone_price(event.id, seat.zone_id if seat else 0)
                    ticket = models.Ticket(
                        event_id=event.id,
                        venue_id=event.venue_id,
                        user_id=db_user.id,
                        order_id=order.id,
                        price=price,
                        attendee_name=db_user.first_name or "",
                        attendee_surname=f"{db_user.last_name1 or ''} {db_user.last_name2 or ''}".strip(),
                        attendee_email=db_user.email or "",
                        attendee_phone=db_user.phone or "",
                        seat_number=f"{seat.row_label}-{seat.seat_label}" if seat else None,
                        event_seat_id=es.id,
                        ticket_code=f"TCKS-{uuid4().hex[:10]}",
                        qr_code=str(uuid4()),
                        status=models.TicketStatus.VALID
                    )

                    self.db.add(ticket)
                    self.db.add(models.OrderItem(
                        order_id=order.id,
                        item_type="SEATED",
                        reference_id=es.seat_id,
                        quantity=1,
                        unit_price=price
                    ))

                    es.status = models.SeatStatus.SOLD
                    total += price

            elif event.event_type == models.EventType.GENERAL:
                attendees = payload.attendees or []
                price = float(event.price or 0)

                if len(attendees) != payload.quantity:
                    raise HTTPException(status_code=400, detail="Quantity no coincide con attendees")

                for attendee in attendees:
                    ticket = models.Ticket(
                        event_id=event.id,
                        venue_id=event.venue_id,
                        user_id=db_user.id,
                        order_id=order.id,
                        price=price,
                        attendee_name=attendee.name,
                        attendee_surname=attendee.surname,
                        attendee_email=attendee.email,
                        attendee_phone=attendee.phone,
                        seat_number=None,
                        ticket_code=f"TCKS-{uuid4().hex[:10]}",
                        qr_code=str(uuid4()),
                        status=models.TicketStatus.VALID
                    )
                    self.db.add(ticket)
                    self.db.add(models.OrderItem(
                        order_id=order.id,
                        item_type="GENERAL",
                        reference_id=None,
                        quantity=1,
                        unit_price=price
                    ))
                    total += price

            elif event.event_type == models.EventType.PASS:
                selected_packs = payload.selected_packs or []

                for pack in selected_packs:
                    qty = pack.quantity
                    if qty <= 0:
                        continue

                    attendees = pack.attendees or []
                    if len(attendees) != qty:
                        raise HTTPException(
                            status_code=400,
                            detail="La cantidad no coincide con attendees del pack"
                        )

                    price = get_packs_price(event.id, pack.pack_id)

                    for attendee in attendees:
                        ticket = models.Ticket(
                            event_id=event.id,
                            venue_id=event.venue_id,
                            user_id=db_user.id,
                            order_id=order.id,
                            price=price,
                            attendee_name=attendee.name,
                            attendee_surname=attendee.surname,
                            attendee_email=attendee.email,
                            attendee_phone=attendee.phone,
                            seat_number=None,
                            ticket_code=f"PASS-{uuid4().hex[:10]}",
                            qr_code=str(uuid4()),
                            status=models.TicketStatus.VALID
                        )
                        self.db.add(ticket)
                        self.db.add(models.OrderItem(
                            order_id=order.id,
                            item_type="PASS",
                            reference_id=pack.pack_id,
                            quantity=1,
                            unit_price=price
                        ))
                        total += price

            else:
                raise HTTPException(status_code=400, detail="Tipo de evento no soportado")

            order.total_amount = total
            self.db.commit()

            return {
                "order_id": order.id,
                "total_amount": total
            }

        except HTTPException:
            self.db.rollback()
            raise
        except Exception as e:
            self.db.rollback()
            raise HTTPException(status_code=500, detail=f"Error interno: {str(e)}")

    def pay_order(self, order_id: int, payload: dict, user_id: int):
        order = self.db.query(models.Order).filter(
            models.Order.id == order_id,
            models.Order.user_id == user_id
        ).with_for_update().first()
        if not order:
            raise HTTPException(404, "Pedido no encontrado")
        if order.status == "paid":
            raise HTTPException(400, "Ya está pagado")

        if not STRIPE_SECRET_KEY:
            raise HTTPException(503, "Stripe no está configurado")

        is_development = ENVIRONMENT.lower() in {"development", "dev", "local"}
        amount = order.total_amount
        amount_in_cents = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if amount_in_cents <= 0:
            raise HTTPException(400, "El importe del pedido debe ser mayor que cero")

        payment_method_id = payload.get("payment_method_id")
        stripe_options = (
            {"stripe_account": order.stripe_connected_account_id}
            if order.stripe_connected_account_id
            else {}
        )

        try:
            if order.stripe_payment_intent_id:
                intent = stripe.PaymentIntent.retrieve(
                    order.stripe_payment_intent_id,
                    **stripe_options
                )
                if intent.status in {"succeeded", "processing"}:
                    if intent.status == "succeeded":
                        order.status = "paid"
                        order.paid_at = order.paid_at or datetime.utcnow()
                    order.stripe_payment_status = intent.status
                    self.db.commit()
                    return self._payment_response(
                        intent,
                        amount_in_cents,
                        order.stripe_connected_account_id
                    )

                if payment_method_id:
                    intent = stripe.PaymentIntent.confirm(
                        intent.id,
                        payment_method=payment_method_id,
                        **stripe_options
                    )
            else:
                connected_account_id = self._get_organizer_stripe_account_id(order)
                platform_fee_amount = self._platform_fee_amount(amount_in_cents)
                payment_params = {
                    "amount": amount_in_cents,
                    "currency": STRIPE_CURRENCY,
                    "application_fee_amount": platform_fee_amount,
                    "automatic_payment_methods": {
                        "enabled": True,
                        "allow_redirects": "never"
                    },
                    "metadata": {
                        "order_id": str(order.id),
                        "user_id": str(user_id),
                        "platform_fee_percent": str(STRIPE_PLATFORM_FEE_PERCENT)
                    },
                    "idempotency_key": f"order-{order.id}-payment"
                }

                if payment_method_id:
                    payment_params.update({
                        "payment_method": payment_method_id,
                        "confirm": True,
                    })

                intent = stripe.PaymentIntent.create(
                    **payment_params,
                    stripe_account=connected_account_id
                )
                order.stripe_connected_account_id = connected_account_id

            order.stripe_payment_intent_id = intent.id
            order.stripe_payment_status = intent.status
        except stripe.StripeError as exc:
            self.db.rollback()
            raise HTTPException(502, f"Stripe rechazó el pago: {str(exc)}")

        order.payment_method = payload["payment_method"]
        if intent.status == "succeeded":
            order.status = "paid"
            order.paid_at = datetime.utcnow()
        self.db.commit()

        return self._payment_response(
            intent,
            amount_in_cents,
            order.stripe_connected_account_id
        )

    def _payment_response(self, intent, amount_in_cents: int, stripe_account_id: str | None):
        return {
            "message": "Pago completado" if intent.status == "succeeded" else "Pago pendiente de confirmación",
            "payment_intent_id": intent.id,
            "status": intent.status,
            "client_secret": intent.client_secret,
            "amount": amount_in_cents,
            "currency": STRIPE_CURRENCY,
            "application_fee_amount": intent.application_fee_amount or 0,
            "stripe_account_id": stripe_account_id,
        }

    def get_order_tickets(self, order_id: int, user_id: int):
        order = self.db.query(models.Order).filter(
            models.Order.id == order_id,
            models.Order.user_id == user_id
        ).first()
        if not order:
            raise HTTPException(404, "Pedido no encontrado")
        return self.db.query(models.Ticket).filter(
            models.Ticket.order_id == order_id,
            models.Ticket.deleted == 0,
            models.Ticket.order.has(models.Order.status == "paid")
        ).all()
