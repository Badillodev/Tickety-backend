from fastapi import HTTPException
from sqlalchemy.orm import Session
import app.models.models as models


class AuditService:
    def __init__(self, db: Session):
        self.db = db

    def get_audit_logs(self):
        return self.db.query(models.AuditLog).order_by(models.AuditLog.id.desc()).limit(100).all()
