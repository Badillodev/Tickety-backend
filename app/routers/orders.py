from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.services.srv_orders import OrderService
import app.schemas.orders as schemas
from app.routers.auth import get_current_user

router = APIRouter(prefix="/orders", tags=["Orders"])

@router.get("/stripe-config")
def get_stripe_config(
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = OrderService(db)
    return service.get_stripe_config()


@router.post("/")
def create_order(
    payload: schemas.OrderRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = OrderService(db)
    return service.create_order(payload, int(user["id"] if user.get("id") is not None else user["id"]))


@router.post("/{order_id}/pay")
def pay_order(
    order_id: int,
    payload: schemas.PayOrderRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = OrderService(db)
    return service.pay_order(
        order_id,
        payload.model_dump(),
        int(user["id"] if user.get("id") is not None else user["id"])
    )


@router.get("/{order_id}/tickets")
def get_order_tickets(
    order_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = OrderService(db)
    return service.get_order_tickets(
        order_id,
        int(user["id"] if user.get("id") is not None else user["id"])
    )
