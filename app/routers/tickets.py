from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List
from app.database import get_db
from app.services.srv_tickets import TicketService
import app.schemas.tickets as schemas
from app.routers.auth import get_current_user

router = APIRouter(prefix="/tickets", tags=["Tickets"])

@router.get("/me", response_model=List[schemas.Ticket])
def get_user_tickets(
    skip: int = 0,
    limit: int = 10,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = TicketService(db)
    return service.get_user_tickets(int(user["id"] if user.get("id") is not None else user["id"]), skip, limit)

@router.get("/me_group", response_model=List[schemas.TicketGroup])
def get_user_ticket_groups(
    skip: int = 0,
    limit: int = 10,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = TicketService(db)
    return service.get_user_ticket_groups(int(user["id"] if user.get("id") is not None else user["id"]), skip, limit)

@router.get("/event/{event_id}", response_model=List[schemas.Ticket])
def get_tickets_by_event(
    event_id: int,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = TicketService(db)
    return service.get_tickets_by_event(event_id, int(user["id"] if user.get("id") is not None else user["id"]), skip, limit)

@router.get("/event_ticket/{event_id}", response_model=List[schemas.Ticket])
def get_event_tickets(
    event_id: int,
    skip: int = 0,
    limit: int = 10,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = TicketService(db)
    return service.get_event_tickets(event_id, int(user["id"] if user.get("id") is not None else user["id"]), skip, limit)

@router.post("/", response_model=schemas.Ticket)
def create_ticket(
    ticket: schemas.TicketCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = TicketService(db)
    return service.create_ticket(ticket, int(user["id"]))

@router.post("/{ticket_id}/transfer", response_model=schemas.Ticket)
def transfer_ticket(
    ticket_id: int,
    new_owner_email: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = TicketService(db)
    return service.transfer_ticket(ticket_id, new_owner_email, int(user["id"] if user.get("id") is not None else user["id"]))

@router.post("/validate-ticket/{event_id}/{ticket_code}")
def validate_ticket(
    event_id: int,
    ticket_code: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = TicketService(db)
    return service.validate_ticket(event_id, ticket_code, int(user["id"] if user.get("id") is not None else user["id"]))
