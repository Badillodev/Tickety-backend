from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, func
from uuid import uuid4
from datetime import datetime, timezone

import app.models.models as models
import app.schemas.tickets as schemas


class TicketService:
    def __init__(self, db: Session):
        self.db = db

    def _get_user_by_id(self, user_id: int) -> models.User:
        user = self.db.query(models.User).filter(
            models.User.id == user_id,
            models.User.deleted == 0
        ).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return user

    def _get_event(self, event_id: int) -> models.Event:
        event = self.db.query(models.Event).filter(
            models.Event.id == event_id,
            models.Event.deleted == 0
        ).first()
        if not event:
            raise HTTPException(status_code=404, detail="Event not found")
        return event

    def get_user_tickets(self, user_id: int, skip: int, limit: int):
        db_user = self._get_user_by_id(user_id)
        return (
            self.db.query(models.Ticket)
            .options(
                joinedload(models.Ticket.event),
                joinedload(models.Ticket.event_seat)
                    .joinedload(models.EventSeat.seat)
                    .joinedload(models.Seat.zone)
            )
            .filter(
                models.Ticket.deleted == 0,
                models.Ticket.order.has(models.Order.status == "paid"),
                (models.Ticket.user_id == db_user.id) |
                (models.Ticket.attendee_email == db_user.email)
            )
            .order_by(models.Ticket.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_user_ticket_groups(self, user_id: int, skip: int, limit: int):
        db_user = self._get_user_by_id(user_id)
        tickets = (
            self.db.query(models.Ticket)
            .options(
                joinedload(models.Ticket.event),
                joinedload(models.Ticket.event_seat)
                    .joinedload(models.EventSeat.seat)
                    .joinedload(models.Seat.zone)
            )
            .filter(
                models.Ticket.deleted == 0,
                models.Ticket.order.has(models.Order.status == "paid"),
                (models.Ticket.user_id == db_user.id) |
                (models.Ticket.attendee_email == db_user.email)
            )
            .order_by(models.Ticket.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

        grouped = {}
        for ticket in tickets:
            event_id = ticket.event_id
            if event_id not in grouped:
                grouped[event_id] = {
                    "event": ticket.event,
                    "tickets": []
                }
            grouped[event_id]["tickets"].append(ticket)

        return list(grouped.values())

    def get_tickets_by_event(self, event_id: int, user_id: int, skip: int, limit: int):
        self._get_user_by_id(user_id)
        event = self._get_event(event_id)
        if event.created_by != user_id:
            raise HTTPException(status_code=403, detail="No tienes permiso para consultar las entradas del evento")

        return (
            self.db.query(models.Ticket)
            .options(
                joinedload(models.Ticket.event),
                joinedload(models.Ticket.event_seat)
                    .joinedload(models.EventSeat.seat)
                    .joinedload(models.Seat.zone),
                joinedload(models.Ticket.pack)
            )
            .filter(
                models.Ticket.event_id == event_id,
                models.Ticket.deleted == 0,
                models.Ticket.order.has(models.Order.status == "paid")
            )
            .order_by(models.Ticket.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_event_tickets(self, event_id: int, user_id: int, skip: int, limit: int):
        db_user = self._get_user_by_id(user_id)
        event = self._get_event(event_id)
        if not event:
            raise HTTPException(status_code=404, detail="Event not found")

        query = self.db.query(models.Ticket).options(
            joinedload(models.Ticket.event)
        ).filter(
            models.Ticket.event_id == event_id,
            models.Ticket.deleted == 0,
            models.Ticket.order.has(models.Order.status == "paid")
        )
        if event.created_by != user_id:
            query = query.filter(
                or_(
                    models.Ticket.user_id == user_id,
                    models.Ticket.attendee_email == db_user.email
                )
            )

        return query.order_by(
            models.Ticket.id.desc()
        ).offset(skip).limit(limit).all()

    def create_ticket(self, ticket: schemas.TicketCreate, current_user_id: int):
        event = self.db.query(models.Event).filter(
            models.Event.id == ticket.event_id,
            models.Event.deleted == 0
        ).first()
        if not event:
            raise HTTPException(status_code=404, detail="Event not found")
        if event.created_by != current_user_id:
            raise HTTPException(status_code=403, detail="No tienes permiso para crear entradas para este evento")

        user = self.db.query(models.User).filter(
            models.User.id == ticket.user_id,
            models.User.deleted == False
        ).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        venue = self.db.query(models.Venues).filter(
            models.Venues.id == ticket.venue_id,
            models.Venues.deleted == 0
        ).first()
        if not venue:
            raise HTTPException(status_code=404, detail="Venue not found")
        if event.venue_id != venue.id:
            raise HTTPException(status_code=403, detail="El recinto no pertenece a este evento")

        ticket_code = f"TICKET-{int(datetime.now(timezone.utc).timestamp())}-{uuid4().hex[:8]}"
        qr_code = str(uuid4())

        db_ticket = models.Ticket(
            event_id=ticket.event_id,
            venue_id=ticket.venue_id,
            user_id=ticket.user_id,
            price=ticket.price,
            seat_number=ticket.seat_number,
            attendee_email=ticket.buyer_email or user.email,
            ticket_code=ticket_code,
            qr_code=qr_code,
            status=models.TicketStatus.VALID
        )

        self.db.add(db_ticket)
        self.db.commit()
        self.db.refresh(db_ticket)

        return db_ticket

    def transfer_ticket(self, ticket_id: int, new_owner_email: str, user_id: int):
        db_user = self._get_user_by_id(user_id)
        ticket = (
            self.db.query(models.Ticket)
            .options(
                joinedload(models.Ticket.event),
                joinedload(models.Ticket.event_seat)
                    .joinedload(models.EventSeat.seat)
                    .joinedload(models.Seat.zone)
            )
            .filter(
                models.Ticket.id == ticket_id,
                models.Ticket.deleted == 0,
                models.Ticket.order.has(models.Order.status == "paid")
            )
            .first()
        )

        if not ticket:
            raise HTTPException(status_code=404, detail="Ticket not found")

        is_owner = ticket.user_id == db_user.id or ticket.attendee_email == db_user.email
        if not is_owner:
            raise HTTPException(status_code=403, detail="You are not the owner of this ticket")

        new_owner = self.db.query(models.User).filter(models.User.email == new_owner_email).first()
        if not new_owner:
            new_owner = models.User(email=new_owner_email)
            self.db.add(new_owner)
            self.db.commit()
            self.db.refresh(new_owner)

        ticket.user_id = new_owner.id
        ticket.attendee_email = new_owner.email
        self.db.commit()
        self.db.refresh(ticket)

        return ticket

    def validate_ticket(self, event_id: int, ticket_code: str, user_id: int):
        db_user = self._get_user_by_id(user_id)
        event = self.db.query(models.Event).filter(
            models.Event.id == event_id,
            models.Event.created_by == db_user.id
        ).first()

        if not event:
            raise HTTPException(status_code=403, detail="You are not allowed to validate tickets for this event")

        ticket = self.db.query(models.Ticket).filter(
            models.Ticket.event_id == event_id,
            models.Ticket.deleted == 0,
            models.Ticket.order.has(models.Order.status == "paid"),
            or_(
                models.Ticket.qr_code == ticket_code,
                models.Ticket.ticket_code == ticket_code
            )
        ).first()

        if not ticket:
            raise HTTPException(status_code=404, detail="Ticket not found")

        if ticket.status == models.TicketStatus.USED:
            raise HTTPException(status_code=400, detail="Ticket already validated")

        if ticket.status == models.TicketStatus.CANCELLED:
            raise HTTPException(status_code=400, detail="Ticket cancelled")

        ticket.status = models.TicketStatus.USED
        ticket.validated_at = func.current_timestamp()
        ticket.validated_by = db_user.id
        self.db.commit()
        self.db.refresh(ticket)

        return {
            "success": True,
            "message": "Ticket validated successfully",
            "ticket_id": ticket.id,
            "ticket_code": ticket.ticket_code,
            "event_id": ticket.event_id,
            "validated_by": db_user.id,
            "validated_at": ticket.validated_at
        }
