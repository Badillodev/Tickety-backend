from fastapi import APIRouter, Depends, HTTPException, Body, File, UploadFile
from sqlalchemy.orm import Session
from typing import List, Optional
from app.database import get_db
import app.models.models as models
import app.schemas.events as schemas
from app.services.srv_events import EventService
from app.services.srv_event_images import upload_event_image
from datetime import datetime, timedelta
from sqlalchemy.orm import joinedload, with_loader_criteria
from sqlalchemy import desc, asc, func, case
from app.routers.auth import get_current_user
import logging

router = APIRouter(prefix="/events", tags=["Events"])


# =========================
# 🔍 GET PAGINADO
# =========================
@router.post("/images", status_code=201)
def upload_image(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    return {"url": upload_event_image(file)}


@router.get("", response_model=List[schemas.EventResponse])
def get_events(
    skip: int = 0,
    limit: int = 10,
    search: Optional[str] = None,
    title: Optional[str] = None,
    artist: Optional[str] = None,
    genre: Optional[str] = None,
    event_type: Optional[str] = None,
    db: Session = Depends(get_db)
):
    # ================================
    # 1️⃣ BASE QUERY (solo IDs paginados)
    # ================================
    base_query = db.query(models.Event.id).filter(
        models.Event.deleted == 0,
        func.coalesce(models.Event.end_date, models.Event.event_date) >= datetime.utcnow()
    )

    # 🔍 BÚSQUEDA GENERAL (busca en múltiples campos)
    if search:
        base_query = base_query.filter(
            (models.Event.title.ilike(f"%{search}%")) |
            (models.Event.artist.ilike(f"%{search}%")) |
            (models.Event.genre.ilike(f"%{search}%")) |
            (models.Event.location.ilike(f"%{search}%")) |
            (models.Event.venue.ilike(f"%{search}%"))
        )

    if title:
        base_query = base_query.filter(models.Event.title.ilike(f"%{title}%"))

    if artist:
        base_query = base_query.filter(models.Event.artist.ilike(f"%{artist}%"))

    if genre:
        base_query = base_query.filter(models.Event.genre == genre)

    if event_type:
        base_query = base_query.filter(models.Event.event_type == event_type)

    base_query = base_query.order_by(
        desc(models.Event.sales_active),
        asc(models.Event.event_date)
    )

    paged_ids = base_query.offset(skip).limit(limit).subquery()

    # ================================
    # 2️⃣ SUBQUERY PRECIO MÍNIMO (TicketPack)
    # ================================
    sub_min_pass = (
        db.query(
            models.TicketPack.event_id,
            func.min(models.TicketPack.price).label("min_price")
        )
        .filter(models.TicketPack.deleted == 0)
        .group_by(models.TicketPack.event_id)
        .subquery()
    )
    
    # ================================
    # 2️⃣ SUBQUERY PRECIO MÍNIMO (SEATED)
    # ================================
    sub_min_seated = (
        db.query(
            models.TicketZonePricing.event_id,
            func.min(models.TicketZonePricing.price).label("min_price")
        )
        .filter(models.TicketZonePricing.deleted == 0)
        .group_by(models.TicketZonePricing.event_id)
        .subquery()
    )

    # ================================
    # 3️⃣ QUERY FINAL (solo eventos paginados)
    # ================================
    query = (
        db.query(
            models.Event,
            func.coalesce(
                case(
                    # 🎫 PASS
                    (
                        models.Event.event_type == models.EventType.PASS,
                        sub_min_pass.c.min_price
                    ),

                    # 💺 SEATED
                    (
                        models.Event.event_type == models.EventType.SEATED,
                        sub_min_seated.c.min_price
                    ),

                    # 🎟 GENERAL (default)
                    else_=models.Event.price
                ),
                models.Event.price
            ).label("final_price")
        )
        .join(paged_ids, models.Event.id == paged_ids.c.id)
        .outerjoin(sub_min_pass, models.Event.id == sub_min_pass.c.event_id)
        .outerjoin(sub_min_seated, models.Event.id == sub_min_seated.c.event_id)
        .order_by(
            desc(models.Event.sales_active),
            asc(models.Event.event_date)
        )
    )
    results = query.all()

    # ================================
    # 4️⃣ SERIALIZACIÓN
    # ================================
    response = []
    for event, final_price in results:
        event_dict = {
            **event.__dict__,
            "price": float(final_price) if final_price is not None else None
        }

        event_dict.pop("_sa_instance_state", None)
        response.append(event_dict)

    return response

@router.get("/my_events", response_model=List[schemas.EventResponse])
def my_events(
    skip: int = 0,
    limit: int = 10,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    logging.info(f"events - my_events - start ")
    query = db.query(models.Event).filter(
        models.Event.deleted == 0,
        models.Event.created_by == current_user["id"]
    ).order_by(
        desc(models.Event.sales_active),   
        asc(models.Event.event_date)       
    )

    return query.offset(skip).limit(limit).all()


# =========================
# � CREATE EVENT (BULK)
# =========================
@router.post("/bulk")
def create_events_bulk(
    data: List[schemas.EventCreateWithRecurring] = Body(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    service = EventService(db)
    return service.create_events_bulk(data, current_user["id"])


@router.get("/{event_id}/pricing-rules", response_model=list[schemas.PricingRule])
def get_pricing_rules(event_id: int, db: Session = Depends(get_db)):

    # Verificar que el evento existe y no está borrado
    event = db.query(models.Event).filter(
        models.Event.id == event_id,
        models.Event.deleted == 0
    ).first()

    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    # Obtener las reglas de pricing
    pricing_rules = db.query(models.PricingRule).filter(
        models.PricingRule.event_id == event_id,
        models.PricingRule.deleted == 0
    ).order_by(models.PricingRule.days_before.desc()).all()

    return pricing_rules


@router.post("/{event_id}/pricing-rules", response_model=schemas.PricingRule)
def create_pricing_rule(
    event_id: int,
    rule: schemas.PricingRuleCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    EventService(db).require_event_owner(event_id, int(current_user["id"]))

    # 2. VALIDAR DUPLICADO (event_id + days_before)
    existing_rule = db.query(models.PricingRule).filter(
        models.PricingRule.event_id == event_id,
        models.PricingRule.days_before == rule.days_before
    ).first()

    if existing_rule:
        raise HTTPException(
            status_code=409,
            detail="Ya existe una regla con esos días de antelación para este evento"
        )

    # 3. Crear regla
    db_rule = models.PricingRule(
        event_id=event_id,
        days_before=rule.days_before,
        price_multiplier=rule.price_multiplier,
        description=rule.description
    )

    db.add(db_rule)
    db.commit()
    db.refresh(db_rule)

    return db_rule


@router.delete("/pricing-rules/{rule_id}", status_code=204)
def delete_pricing_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):

    # 1. Buscar la regla
    rule = db.query(models.PricingRule).filter(
        models.PricingRule.id == rule_id,
        models.PricingRule.deleted == 0
    ).first()

    if not rule:
        raise HTTPException(status_code=404, detail="Pricing rule not found")

    EventService(db).require_event_owner(rule.event_id, int(current_user["id"]))

    # 2. Soft delete
    rule.deleted = 1

    db.commit()

    return




# =========================
# 🔍 GET BY ID
# =========================
@router.get("/{event_id}", response_model=schemas.GetEventWithRecurring)
def get_event(event_id: int, db: Session = Depends(get_db)):
    service = EventService(db)
    return service.get_event(event_id)



# =========================
# ✏️ UPDATE
# =========================
@router.put("/{event_id}", response_model=schemas.EventResponse)
def update_event(
    event_id: int,
    event_data: schemas.EventUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    service = EventService(db)
    return service.update_event(event_id, event_data, current_user["id"])


# =========================
# 🗑 SOFT DELETE
# =========================
@router.delete("/{event_id}")
def delete_event(
    event_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    service = EventService(db)
    return service.delete_event(event_id, current_user["id"])

# =========================
# 🔁 TOGGLE SALES
# =========================
@router.patch("/{event_id}/toggle_sales", response_model=schemas.EventResponse)
def toggle_sales(event_id: int, db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)):
    service = EventService(db)
    return service.toggle_sales(event_id, current_user["id"])

