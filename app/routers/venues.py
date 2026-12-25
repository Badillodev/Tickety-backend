from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from app.database import get_db
import app.schemas.venues as schemas
from app.services.srv_venues import VenueService
from app.routers.auth import get_current_user

router = APIRouter(prefix="/venues", tags=["Venues"])

@router.get("", response_model=List[schemas.VenuesResponse])
def get_venues(
    skip: int = 0,
    limit: int = 10,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    service = VenueService(db)
    return service.get_venues(int(current_user["id"]), skip, limit)

@router.get("/my_venues", response_model=List[schemas.VenuesResponse])
def my_venues(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    service = VenueService(db)
    return service.my_venues(int(current_user["id"]))

@router.get("/{venue_id}", response_model=schemas.VenuesResponse)
def get_venue_by_id(
    venue_id: int,
    db: Session = Depends(get_db)
):
    service = VenueService(db)
    return service.get_venue_by_id(venue_id)

@router.delete("/{venue_id}")
def delete_venue(
    venue_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    service = VenueService(db)
    return service.delete_venue(venue_id, int(current_user["id"]))

@router.post("", response_model=schemas.VenuesResponse)
def create_venue(
    data: schemas.VenueCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    service = VenueService(db)
    return service.create_venue(data, int(current_user["id"]))

@router.put("/{venue_id}", response_model=schemas.VenuesResponse)
def update_venue(
    venue_id: int,
    data: schemas.VenueCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    service = VenueService(db)
    return service.update_venue(venue_id, data, int(current_user["id"]))

@router.get("/{venue_id}/zones", response_model=List[schemas.VenueZoneResponse])
def get_zones_by_venue(
    venue_id: int,
    db: Session = Depends(get_db)
):
    service = VenueService(db)
    return service.get_zones_by_venue(venue_id)

@router.post("/{venue_id}/seats", response_model=list[schemas.SeatResponse])
def create_seats_for_venue(
    venue_id: int,
    request: schemas.CreateSeatsRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    service = VenueService(db)
    return service.create_seats_for_venue(venue_id, request, int(current_user["id"]))

@router.get("/{venue_id}/seats", response_model=List[schemas.VenueZoneSeatsResponse])
def get_zone_seats_by_venue(
    venue_id: int,
    db: Session = Depends(get_db)
):
    service = VenueService(db)
    return service.get_zone_seats_by_venue(venue_id)

@router.get("/{venue_id}/seats/{event_id}")
def get_event_zone_seats_by_venue(
    venue_id: int,
    event_id: int,
    db: Session = Depends(get_db)
):
    service = VenueService(db)
    return service.get_event_zone_seats_by_venue(venue_id, event_id)

@router.get("/{venue_id}/zones/{zone_id}/seats", response_model=List[schemas.SeatResponse])
def get_seats_by_zone(
    venue_id: int,
    zone_id: int,
    db: Session = Depends(get_db)
):
    service = VenueService(db)
    return service.get_seats_by_zone(venue_id, zone_id)

@router.delete("/{venue_id}/seats")
def delete_venue_seats(
    venue_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    service = VenueService(db)
    return service.delete_venue_seats(venue_id, int(current_user["id"]))

@router.delete("/{venue_id}/zones/{zone_id}/seats")
def delete_zone_seats(
    venue_id: int,
    zone_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    service = VenueService(db)
    return service.delete_zone_seats(venue_id, zone_id, int(current_user["id"]))
