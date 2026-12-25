from fastapi import APIRouter, Depends, HTTPException
from app.routers.auth import get_current_user

router = APIRouter(prefix="/audit", tags=["Audit"])

@router.get("/", dependencies=[Depends(get_current_user)])
def get_audit_logs():
    raise HTTPException(
        status_code=403,
        detail="La lectura de auditoría requiere un rol administrador, aún no disponible"
    )
