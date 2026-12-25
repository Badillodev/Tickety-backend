from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

import app.models.models as models
import app.schemas.events as schemas


class EventService:
    def __init__(self, db: Session):
        self.db = db

    def _get_event_or_404(self, event_id: int) -> models.Event:
        event = self.db.query(models.Event).filter(
            models.Event.id == event_id,
            models.Event.deleted == 0
        ).first()

        if not event:
            raise HTTPException(status_code=404, detail="Event not found")

        return event

    def _get_venue_or_404(
        self,
        venue_id: int,
        current_user_id: int
    ) -> models.Venues:
        venue = self.db.query(models.Venues).filter(
            models.Venues.id == venue_id,
            models.Venues.deleted == 0
        ).first()

        if not venue:
            raise HTTPException(status_code=404, detail="Venue not found")
        if venue.created_by != current_user_id:
            raise HTTPException(status_code=403, detail="No tienes permiso para usar este recinto")

        return venue

    def _validate_seated_venue(
        self,
        event_type: models.EventType,
        venue_id: Optional[int],
        current_user_id: int
    ):
        venue = (
            self._get_venue_or_404(venue_id, current_user_id)
            if venue_id
            else None
        )

        if event_type == models.EventType.SEATED:
            if venue is None:
                raise HTTPException(
                    status_code=400,
                    detail="El evento con asientos requiere un recinto numerado."
                )

            if not venue.seats:
                raise HTTPException(
                    status_code=400,
                    detail="El recinto debe tener asientos numerados para un evento con asientos."
                )

    def _create_event_model(
        self,
        event: schemas.EventCreateWithRecurring,
        current_user_id: int,
        event_date: datetime,
        event_type: models.EventType
    ) -> models.Event:
        event_duration = (
            event.end_date - event.event_date
            if event.end_date
            else timedelta(0)
        )
        new_event = models.Event(
            title=event.title,
            artist=event.artist,
            genre=event.genre,
            event_date=event_date,
            end_date=event_date + event_duration,
            description=event.description,
            location=event.location,
            venue=event.venue,
            venue_id=event.venue_id,
            event_type=event_type,
            price=event.price or 0,
            image=event.image,
            seat_map=event.seat_map,
            created_by=current_user_id
        )

        self.db.add(new_event)
        self.db.flush()

        return new_event

    def _create_ticket_packs(self, event_id: int, ticket_packs: List[schemas.TicketPackCreate]):
        for pack in ticket_packs:
            name = getattr(pack, "name", None) if pack is not None else None
            if name is None:
                name = pack["name"]

            description = getattr(pack, "description", None)
            if description is None:
                description = pack.get("description", "")

            price = getattr(pack, "price", None)
            if price is None:
                price = pack["price"]

            capacity = getattr(pack, "capacity", None)
            if capacity is None:
                capacity = pack["capacity"]

            self.db.add(models.TicketPack(
                event_id=event_id,
                name=name,
                description=description or "",
                price=price,
                capacity=capacity
            ))

    def _create_zone_pricing(self, event_id: int, zone_pricing: List[schemas.ZonePricingCreate]):
        for zone in zone_pricing:
            zone_id = getattr(zone, "zone_id", None)
            if zone_id is None:
                zone_id = zone["zone_id"]

            zone_name = getattr(zone, "zone_name", None)
            if zone_name is None:
                zone_name = zone.get("zone_name")

            price = getattr(zone, "price", None)
            if price is None:
                price = zone["price"]

            self.db.add(models.TicketZonePricing(
                event_id=event_id,
                zone_id=zone_id,
                zone_name=zone_name,
                price=price
            ))

    def _generate_event_seats(self, event_id: int, venue_id: int):
        seats = self.db.query(models.Seat).filter(
            models.Seat.venue_id == venue_id
        ).all()

        for seat in seats:
            self.db.add(models.EventSeat(
                event_id=event_id,
                seat_id=seat.id,
                status=models.SeatStatus.AVAILABLE
            ))

    def _parse_end_date(self, end_date: Optional[str]) -> Optional[datetime]:
        if not end_date:
            return None
        return datetime.fromisoformat(end_date) if isinstance(end_date, str) else end_date

    def create_events_bulk(
        self,
        data: List[schemas.EventCreateWithRecurring],
        current_user_id: int
    ):
        created = []

        for event in data:
            if event.end_date and event.end_date < event.event_date:
                raise HTTPException(
                    status_code=400,
                    detail="La fecha de fin no puede ser anterior a la fecha de inicio"
                )
            event_type = models.EventType(event.event_type or models.EventType.GENERAL.value)
            self._validate_seated_venue(event_type, event.venue_id, current_user_id)

            recurring = event.recurring or schemas.RecurringConfig(enabled=False)
            base_date = event.event_date

            new_event = self._create_event_model(event, current_user_id, base_date, event_type)
            if event.ticket_packs:
                self._create_ticket_packs(new_event.id, event.ticket_packs)
            if event.zone_pricing:
                self._create_zone_pricing(new_event.id, event.zone_pricing)
            if new_event.event_type == models.EventType.SEATED:
                self._generate_event_seats(new_event.id, new_event.venue_id)

            created.append(new_event)

            if recurring.enabled and recurring.days_of_week and recurring.end_date:
                end_date = self._parse_end_date(recurring.end_date)
                current_date = base_date

                while current_date <= end_date:
                    current_date += timedelta(days=1)
                    if current_date.weekday() in recurring.days_of_week:
                        repeat_event = self._create_event_model(
                            event,
                            current_user_id,
                            current_date,
                            event_type
                        )

                        if event.ticket_packs:
                            self._create_ticket_packs(repeat_event.id, event.ticket_packs)
                        if event.zone_pricing:
                            self._create_zone_pricing(repeat_event.id, event.zone_pricing)
                        if repeat_event.event_type == models.EventType.SEATED:
                            self._generate_event_seats(repeat_event.id, repeat_event.venue_id)

                        created.append(repeat_event)

        self.db.commit()

        return {
            "success": True,
            "created": len(created),
            "events": created
        }

    def get_event(self, event_id: int) -> models.Event:
        event = self.db.query(models.Event).options(
            joinedload(models.Event.zone_pricing).joinedload(models.TicketZonePricing.zone)
        ).filter(
            models.Event.id == event_id,
            models.Event.deleted == 0
        ).first()

        if not event:
            raise HTTPException(status_code=404, detail="Event not found")

        event.zone_pricing = [
            zp for zp in event.zone_pricing
            if zp.deleted == 0 and zp.zone is not None and zp.zone.zone_type != "escenario"
        ]
        event.organizer = self.db.query(models.User).filter(
            models.User.id == event.created_by,
            models.User.deleted == 0
        ).first()

        return event

    def require_event_owner(self, event_id: int, current_user_id: int) -> models.Event:
        event = self._get_event_or_404(event_id)
        if event.created_by != current_user_id:
            raise HTTPException(status_code=403, detail="No tienes permiso para gestionar este evento")
        return event

    def update_event(
        self,
        event_id: int,
        event_data: schemas.EventUpdate,
        current_user_id: int
    ) -> models.Event:
        event = self.require_event_owner(event_id, current_user_id)

        data = event_data.dict(exclude_unset=True)

        effective_start = data.get("event_date", event.event_date)
        effective_end = data.get("end_date", event.end_date)
        if effective_end and effective_end < effective_start:
            raise HTTPException(
                status_code=400,
                detail="La fecha de fin no puede ser anterior a la fecha de inicio"
            )

        if "event_type" in data or "venue_id" in data:
            new_type = models.EventType(data.get("event_type", event.event_type))
            new_venue_id = data.get("venue_id", event.venue_id)
            self._validate_seated_venue(new_type, new_venue_id, current_user_id)

        simple_fields = [
            "title", "artist", "event_date", "location",
            "venue", "venue_id", "event_type",
            "price", "image", "genre", "seat_map", "description"
        ]

        for field in simple_fields:
            if field in data:
                setattr(event, field, data[field])

        if "event_date" in data and "end_date" not in data:
            event.end_date = data["event_date"]
        elif "end_date" in data:
            event.end_date = data["end_date"] or event.event_date

        if "zone_pricing" in data:
            self.db.query(models.TicketZonePricing).filter(
                models.TicketZonePricing.event_id == event_id
            ).delete()

            if data["zone_pricing"]:
                self._create_zone_pricing(event_id, data["zone_pricing"])

        if "ticket_packs" in data:
            self.db.query(models.TicketPack).filter(
                models.TicketPack.event_id == event_id
            ).delete()

            if data["ticket_packs"]:
                self._create_ticket_packs(event_id, data["ticket_packs"])

        self.db.commit()
        self.db.refresh(event)

        return event

    def delete_event(self, event_id: int, current_user_id: int):
        event = self.require_event_owner(event_id, current_user_id)

        event.deleted = 1
        self.db.commit()

        return {"message": "Event deleted (soft delete)"}

    def toggle_sales(self, event_id: int, current_user_id: int) -> models.Event:
        event = self.require_event_owner(event_id, current_user_id)

        event.sales_active = 0 if event.sales_active == 1 else 1
        self.db.commit()
        self.db.refresh(event)

        return event
