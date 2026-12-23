from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.services.srv_audit import AuditService

router = APIRouter(prefix="/audit", tags=["Audit"])

@router.get("/")
def get_audit_logs(db: Session = Depends(get_db)):
    service = AuditService(db)
    return service.get_audit_logs()
