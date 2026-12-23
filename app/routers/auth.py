from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database import get_db
from app.services.srv_auth import AuthService
from app.schemas.auth import UpdateUserRequest
from app.config import JWT_SECRET, JWT_ALGORITHM, STRIPE_SECRET_KEY
import jwt
import stripe

router = APIRouter(prefix="/auth", tags=["Auth"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/google")
stripe.api_key = STRIPE_SECRET_KEY

class GoogleToken(BaseModel):
    token: str


def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id: str = payload.get("id")
        email: str = payload.get("email")

        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token inválido"
            )

        return {
            "id": user_id,
            "email": email
        }
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado"
        )

@router.post("/google")
def google_login(data: GoogleToken, db: Session = Depends(get_db)):
    service = AuthService(db)
    return service.google_login(data.token)

@router.get("/me")
def get_me(
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = AuthService(db)
    return service.get_me(int(user["id"] if user.get("id") is not None else user["id"]))

@router.put("/me")
def update_me(
    data: UpdateUserRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = AuthService(db)
    return service.update_me(int(user["id"] if user.get("id") is not None else user["id"]), data)

@router.get("/subscriptions")
def get_subscriptions(db: Session = Depends(get_db)):
    service = AuthService(db)
    return service.get_subscriptions()

@router.post("/subscription/activate")
def activate_subscription(
    subscription_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = AuthService(db)
    return service.activate_subscription(int(user["id"] if user.get("id") is not None else user["id"]), subscription_id)

@router.post("/subscription/cancel")
def cancel_subscription(
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    service = AuthService(db)
    return service.cancel_subscription(int(user["id"] if user.get("id") is not None else user["id"]))

@router.post("/invoice/{invoice_id}/pay")
def pay_invoice(
    invoice_id: int,
    db: Session = Depends(get_db)
):
    service = AuthService(db)
    return service.pay_invoice(invoice_id)

@router.post("/stripe/connect")
def connect_stripe(
    current_user_data: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    service = AuthService(db)
    return service.connect_stripe(int(current_user_data["id"] if current_user_data.get("id") is not None else current_user_data["id"]))

@router.get("/stripe/status")
def get_stripe_status(
    current_user_data: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    service = AuthService(db)
    return service.get_stripe_status(int(current_user_data["id"] if current_user_data.get("id") is not None else current_user_data["id"]))

@router.delete("/stripe/disconnect")
def disconnect_stripe(
    current_user_data: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    service = AuthService(db)
    return service.disconnect_stripe(int(current_user_data["id"] if current_user_data.get("id") is not None else current_user_data["id"]))
