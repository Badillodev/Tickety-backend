from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import asc
from collections import defaultdict
from datetime import datetime

import app.models.models as models
import app.schemas.venues as schemas


class VenueService:
    def __init__(self, db: Session):
        self.db = db

    def _get_venue(self, venue_id: int, require_owner_id: int = None) -> models.Venues:
        query = self.db.query(models.Venues).filter(models.Venues.id == venue_id)
        if require_owner_id is not None:
            query = query.filter(models.Venues.created_by == require_owner_id)
        venue = query.first()

        if not venue:
            raise HTTPException(status_code=404, detail="Venue not found")

        return venue

    def get_venues(self, user_id: int, skip: int, limit: int):
        return (
            self.db.query(models.Venues)
            .filter(models.Venues.deleted == 0, models.Venues.created_by == user_id)
            .order_by(asc(models.Venues.name))
            .offset(skip)
            .limit(limit)
            .all()
        )

    def my_venues(self, user_id: int):
        return (
            self.db.query(models.Venues)
            .filter(models.Venues.deleted == 0, models.Venues.created_by == user_id)
            .order_by(asc(models.Venues.name))
            .all()
        )

    def get_venue_by_id(self, venue_id: int):
        venue = (
            self.db.query(models.Venues)
            .filter(models.Venues.id == venue_id, models.Venues.deleted == 0)
            .first()
        )
        if not venue:
            raise HTTPException(status_code=404, detail="Venue not found")
        return venue

    def delete_venue(self, venue_id: int, user_id: int):
        venue = self._get_venue(venue_id, require_owner_id=user_id)
        if venue.deleted == 1:
            raise HTTPException(status_code=400, detail="Venue already deleted")

        venue.deleted = 1
        self.db.commit()
        return {"message": "Venue deleted successfully"}

    def create_venue(self, data: schemas.VenueCreate, user_id: int):
        venue = models.Venues(
            name=data.name,
            location=data.location,
            capacity=data.capacity,
            seats=data.seats,
            created_by=user_id,
            deleted=False
        )
        self.db.add(venue)
        self.db.commit()
        self.db.refresh(venue)

        for zone in data.zones:
            db_zone = models.VenueZone(
                venue_id=venue.id,
                name=zone.name,
                capacity=zone.capacity,
                price=zone.price,
                zone_type=zone.zone_type or 'general',
                numbered_seats=zone.numbered_seats if zone.numbered_seats is not None else 0,
                posicion_x=zone.posicion_x,
                posicion_y=zone.posicion_y,
                ancho=zone.ancho,
                alto=zone.alto,
                deleted=False
            )
            self.db.add(db_zone)

        self.db.commit()
        return venue

    def update_venue(self, venue_id: int, data: schemas.VenueCreate, user_id: int):
        venue = self._get_venue(venue_id, require_owner_id=user_id)

        venue.name = data.name
        venue.location = data.location
        venue.capacity = data.capacity
        venue.seats = data.seats
        venue.updated_by = user_id
        venue.updated_at = datetime.today()
        self.db.commit()

        self.db.query(models.VenueZone).filter(
            models.VenueZone.venue_id == venue_id
        ).update({"deleted": True})
        self.db.commit()

        for zone in data.zones:
            self.db.add(models.VenueZone(
                venue_id=venue_id,
                name=zone.name,
                capacity=zone.capacity,
                price=zone.price,
                zone_type=zone.zone_type or 'general',
                numbered_seats=zone.numbered_seats if zone.numbered_seats is not None else 0,
                posicion_x=zone.posicion_x,
                posicion_y=zone.posicion_y,
                ancho=zone.ancho,
                alto=zone.alto,
                deleted=False,
                created_at=datetime.today()
            ))

        self.db.commit()
        return venue

    def get_zones_by_venue(self, venue_id: int):
        venue = self.get_venue_by_id(venue_id)
        return (
            self.db.query(models.VenueZone)
            .filter(models.VenueZone.venue_id == venue_id, models.VenueZone.deleted == 0)
            .all()
        )

    def create_seats_for_venue(
        self,
        venue_id: int,
        request: schemas.CreateSeatsRequest,
        user_id: int
    ):
        venue = self._get_venue(venue_id, require_owner_id=user_id)
        zone = self.db.query(models.VenueZone).filter(
            models.VenueZone.id == request.zone_id,
            models.VenueZone.venue_id == venue.id,
            models.VenueZone.deleted == 0
        ).first()
        if not zone:
            raise HTTPException(status_code=404, detail="Zone not found")

        new_seats = []

        for row in request.rows:
            for i in range(1, request.seats_per_row + 1):
                seat = models.Seat(
                    venue_id=venue_id,
                    zone_id=request.zone_id,
                    row_label=row,
                    seat_label=str(i),
                    deleted=False
                )
                self.db.add(seat)
                self.db.flush()
                new_seats.append(seat)

        self.db.commit()
        return new_seats

    def get_zone_seats_by_venue(self, venue_id: int):
        self.get_venue_by_id(venue_id)
        zones = (
            self.db.query(models.VenueZone)
            .filter(models.VenueZone.venue_id == venue_id, models.VenueZone.deleted == 0)
            .all()
        )
        seats = (
            self.db.query(models.Seat)
            .filter(models.Seat.venue_id == venue_id, models.Seat.deleted == 0)
            .all()
        )
        seats_by_zone = defaultdict(list)
        for seat in seats:
            seats_by_zone[seat.zone_id].append(seat)

        result = []
        for zone in zones:
            result.append({
                "zone_id": zone.id,
                "zone_name": zone.name,
                "seats": seats_by_zone.get(zone.id, [])
            })

        return result

    def get_event_zone_seats_by_venue(self, venue_id: int, event_id: int):
        self.get_venue_by_id(venue_id)
        event = self._get_event(event_id)

        zones = (
            self.db.query(models.VenueZone)
            .filter(models.VenueZone.venue_id == venue_id, models.VenueZone.deleted == 0)
            .all()
        )
        seats = (
            self.db.query(models.Seat)
            .filter(models.Seat.venue_id == venue_id, models.Seat.deleted == 0)
            .all()
        )
        event_seats = (
            self.db.query(models.EventSeat)
            .filter(models.EventSeat.event_id == event_id)
            .all()
        )
        seat_status_map = {es.seat_id: es.status for es in event_seats}
        zone_pricing = (
            self.db.query(models.TicketZonePricing)
            .filter(models.TicketZonePricing.event_id == event_id)
            .all()
        )
        zone_price_map = {zp.zone_id: zp.price for zp in zone_pricing}

        seats_by_zone = defaultdict(list)
        for seat in seats:
            seats_by_zone[seat.zone_id].append({
                "id": seat.id,
                "row_label": seat.row_label,
                "seat_label": seat.seat_label,
                "zone_id": seat.zone_id,
                "venue_id": seat.venue_id,
                "status": seat_status_map.get(seat.id, models.SeatStatus.AVAILABLE),
                "price": zone_price_map.get(seat.zone_id, 0)
            })

        result = []
        for zone in zones:
            result.append({
                "zone_id": zone.id,
                "zone_name": zone.name,
                "seats": seats_by_zone.get(zone.id, [])
            })

        return result

    def get_seats_by_zone(self, venue_id: int, zone_id: int):
        self.get_venue_by_id(venue_id)
        zone = self.db.query(models.VenueZone).filter(
            models.VenueZone.id == zone_id,
            models.VenueZone.venue_id == venue_id,
            models.VenueZone.deleted == 0
        ).first()
        if not zone:
            raise HTTPException(status_code=404, detail="Zone not found")

        return (
            self.db.query(models.Seat)
            .filter(models.Seat.venue_id == venue_id, models.Seat.zone_id == zone_id, models.Seat.deleted == 0)
            .all()
        )

    def delete_venue_seats(self, venue_id: int, user_id: int):
        self._get_venue(venue_id, require_owner_id=user_id)
        self.db.query(models.Seat).filter(models.Seat.venue_id == venue_id).update({"deleted": True})
        self.db.commit()
        return {"message": "Venue seats deleted successfully"}

    def delete_zone_seats(self, venue_id: int, zone_id: int, user_id: int):
        self._get_venue(venue_id, require_owner_id=user_id)
        zone = self.db.query(models.VenueZone).filter(
            models.VenueZone.id == zone_id,
            models.VenueZone.venue_id == venue_id,
            models.VenueZone.deleted == 0
        ).first()
        if not zone:
            raise HTTPException(status_code=404, detail="Zone not found")

        self.db.query(models.Seat).filter(models.Seat.venue_id == venue_id, models.Seat.zone_id == zone_id).update({"deleted": True})
        self.db.commit()
        return {"message": "Zone seats deleted successfully"}

    def _get_event(self, event_id: int) -> models.Event:
        event = self.db.query(models.Event).filter(models.Event.id == event_id).first()
        if not event:
            raise HTTPException(status_code=404, detail="Event not found")
        return event
