from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.admin_operations import audit
from app.db import get_db
from app.models import Order, ProviderProfile, Quote, SupportCase, SupportMessage, User
from app.security import get_current_user

router = APIRouter(tags=["support"])


class SupportCaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str = Field(min_length=3, max_length=180)
    message: str = Field(min_length=5, max_length=5000)
    category: str = Field(default="general", pattern=r"^(general|order|payment|safety|provider|technical)$")
    order_id: UUID | None = None


class SupportMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=2, max_length=5000)


class SupportCaseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str | None = Field(default=None, pattern=r"^(open|in_progress|resolved|closed)$")
    priority: str | None = Field(default=None, pattern=r"^(low|normal|high|urgent)$")
    assigned_to_user_id: UUID | None = None
    reason: str = Field(default="به‌روزرسانی پرونده توسط مدیر", min_length=5, max_length=1000)


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="دسترسی مدیر سامانه لازم است.")


def _case_access(case: SupportCase, user: User) -> None:
    if user.role != "admin" and case.created_by_user_id != user.id:
        raise HTTPException(status_code=404, detail="پرونده پشتیبانی پیدا نشد.")


def _message_payload(message: SupportMessage, db: Session) -> dict:
    author = db.get(User, message.author_user_id)
    return {
        "id": str(message.id),
        "author_user_id": str(message.author_user_id),
        "author_name": author.full_name if author else None,
        "author_role": author.role if author else None,
        "body": message.body,
        "is_internal": message.is_internal,
        "created_at": message.created_at,
    }


def _case_payload(case: SupportCase, db: Session, *, include_messages: bool = False, admin_view: bool = False) -> dict:
    creator = db.get(User, case.created_by_user_id)
    result = {
        "id": str(case.id),
        "created_by_user_id": str(case.created_by_user_id),
        "created_by_phone": creator.phone if creator else None,
        "created_by_name": creator.full_name if creator else None,
        "order_id": str(case.order_id) if case.order_id else None,
        "subject": case.subject,
        "category": case.category,
        "status": case.status,
        "priority": case.priority,
        "assigned_to_user_id": str(case.assigned_to_user_id) if case.assigned_to_user_id else None,
        "created_at": case.created_at,
        "updated_at": case.updated_at,
        "resolved_at": case.resolved_at,
    }
    if include_messages:
        query = select(SupportMessage).where(SupportMessage.case_id == case.id)
        if not admin_view:
            query = query.where(SupportMessage.is_internal.is_(False))
        messages = db.scalars(query.order_by(SupportMessage.created_at.asc())).all()
        result["messages"] = [_message_payload(item, db) for item in messages]
    return result


def _create_message(db: Session, case: SupportCase, user: User, body: str) -> SupportMessage:
    message = SupportMessage(case_id=case.id, author_user_id=user.id, body=body.strip())
    db.add(message)
    case.updated_at = datetime.now(timezone.utc)
    if case.status == "resolved":
        case.status = "in_progress"
        case.resolved_at = None
    db.commit()
    db.refresh(message)
    return message


@router.post("/api/v1/support/cases", status_code=status.HTTP_201_CREATED)
def create_support_case(
    payload: SupportCaseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.order_id is not None:
        order = db.get(Order, payload.order_id)
        if order is None:
            raise HTTPException(status_code=404, detail="سفارش موردنظر پیدا نشد.")
        provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
        provider_participant = False
        if provider is not None:
            provider_participant = (
                order.assigned_provider_id == provider.id
                or db.scalar(select(Quote.id).where(
                    Quote.order_id == order.id,
                    Quote.provider_id == provider.id,
                )) is not None
            )
        if order.customer_id != current_user.id and not provider_participant:
            raise HTTPException(status_code=403, detail="فقط طرف‌های همان سفارش می‌توانند درباره آن پرونده ثبت کنند.")
    case = SupportCase(
        created_by_user_id=current_user.id,
        order_id=payload.order_id,
        subject=payload.subject.strip(),
        category=payload.category,
    )
    db.add(case)
    db.flush()
    db.add(SupportMessage(case_id=case.id, author_user_id=current_user.id, body=payload.message.strip()))
    db.commit()
    db.refresh(case)
    return _case_payload(case, db, include_messages=True)


@router.get("/api/v1/support/cases")
def list_my_support_cases(
    case_status: str | None = Query(default=None, alias="status", pattern=r"^(open|in_progress|resolved|closed)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = select(SupportCase).where(SupportCase.created_by_user_id == current_user.id)
    if case_status:
        query = query.where(SupportCase.status == case_status)
    total = db.scalar(select(func.count(SupportCase.id)).where(
        SupportCase.created_by_user_id == current_user.id,
        *([SupportCase.status == case_status] if case_status else []),
    )) or 0
    rows = db.scalars(query.order_by(SupportCase.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [_case_payload(item, db) for item in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/api/v1/support/cases/{case_id}")
def get_support_case(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = db.get(SupportCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="پرونده پشتیبانی پیدا نشد.")
    _case_access(case, current_user)
    return _case_payload(case, db, include_messages=True, admin_view=current_user.role == "admin")


@router.post("/api/v1/support/cases/{case_id}/messages", status_code=status.HTTP_201_CREATED)
def reply_to_support_case(
    case_id: UUID,
    payload: SupportMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = db.get(SupportCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="پرونده پشتیبانی پیدا نشد.")
    _case_access(case, current_user)
    if case.status == "closed":
        raise HTTPException(status_code=409, detail="پرونده بسته شده است؛ برای پیگیری جدید پرونده تازه ثبت کنید.")
    message = _create_message(db, case, current_user, payload.body)
    return _message_payload(message, db)


@router.get("/api/v1/admin/support/assignees")
def admin_support_assignees(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    users = db.scalars(
        select(User).where(User.role == "admin", User.is_active.is_(True))
        .order_by(User.full_name.asc(), User.phone.asc())
    ).all()
    return {"items": [{"id": str(user.id), "name": user.full_name or user.phone or "مدیر"} for user in users]}


@router.get("/api/v1/admin/support/cases")
def admin_list_support_cases(
    case_status: str | None = Query(default=None, alias="status", pattern=r"^(open|in_progress|resolved|closed)$"),
    priority: str | None = Query(default=None, pattern=r"^(low|normal|high|urgent)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    filters = []
    if case_status:
        filters.append(SupportCase.status == case_status)
    if priority:
        filters.append(SupportCase.priority == priority)
    total = db.scalar(select(func.count(SupportCase.id)).where(*filters)) or 0
    rows = db.scalars(
        select(SupportCase).where(*filters).order_by(SupportCase.updated_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [_case_payload(item, db) for item in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/api/v1/admin/support/cases/{case_id}")
def admin_get_support_case(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    case = db.get(SupportCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="پرونده پشتیبانی پیدا نشد.")
    return _case_payload(case, db, include_messages=True, admin_view=True)


@router.post("/api/v1/admin/support/cases/{case_id}/messages", status_code=status.HTTP_201_CREATED)
def admin_reply_to_support_case(
    case_id: UUID,
    payload: SupportMessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    case = db.get(SupportCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="پرونده پشتیبانی پیدا نشد.")
    if case.status == "closed":
        raise HTTPException(status_code=409, detail="پرونده بسته شده است.")
    message = _create_message(db, case, current_user, payload.body)
    return _message_payload(message, db)


@router.patch("/api/v1/admin/support/cases/{case_id}")
def admin_update_support_case(
    case_id: UUID,
    payload: SupportCaseUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    case = db.get(SupportCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="پرونده پشتیبانی پیدا نشد.")
    previous = {"status": case.status, "priority": case.priority, "assigned_to_user_id": str(case.assigned_to_user_id) if case.assigned_to_user_id else None}
    if payload.assigned_to_user_id is not None:
        assignee = db.get(User, payload.assigned_to_user_id)
        if assignee is None or assignee.role != "admin" or not assignee.is_active:
            raise HTTPException(status_code=422, detail="مسئول پرونده باید حساب مدیر فعال باشد.")
        case.assigned_to_user_id = assignee.id
    if payload.status is not None:
        case.status = payload.status
        case.resolved_at = datetime.now(timezone.utc) if payload.status in {"resolved", "closed"} else None
    if payload.priority is not None:
        case.priority = payload.priority
    case.updated_at = datetime.now(timezone.utc)
    audit(
        db,
        current_user,
        "support.case_updated",
        "support_case",
        str(case.id),
        payload.reason,
        {"from": previous, "to": {"status": case.status, "priority": case.priority, "assigned_to_user_id": str(case.assigned_to_user_id) if case.assigned_to_user_id else None}},
    )
    db.commit()
    db.refresh(case)
    return _case_payload(case, db)
