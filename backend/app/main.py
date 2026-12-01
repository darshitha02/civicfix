import logging
import secrets
from pathlib import Path

import jwt
from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from .ai import classify, priority
from .audit import record_audit
from .config import settings
from .database import SessionLocal, get_db
from .matching import similarity, token_similarity
from .models import (
    AuditLog,
    Complaint,
    ImageAttachment,
    Priority,
    Role,
    Status,
    User,
)
from .notifications import notify_complaint
from .realtime import complaint_sockets
from .schemas import (
    AssignIn,
    ComplaintIn,
    DuplicateCheck,
    Login,
    Register,
    StatusIn,
)
from .security import (
    current_user,
    hash_password,
    roles,
    token_for,
    verify_password,
)
from .storage import delete_image, read_image, save_image

logger = logging.getLogger(__name__)
app = FastAPI(title="CivicFix API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip()],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def user_data(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role.value,
        "phone": user.phone,
    }


def complaint_data(complaint: Complaint, db: Session) -> dict:
    citizen = db.get(User, complaint.citizen_id)
    staff = db.get(User, complaint.assigned_staff_id) if complaint.assigned_staff_id else None
    images = (
        db.query(ImageAttachment)
        .filter(ImageAttachment.complaint_id == complaint.id)
        .order_by(ImageAttachment.created_at)
        .all()
    )
    return {
        "id": complaint.id,
        "complaint_number": complaint.complaint_number,
        "title": complaint.title,
        "description": complaint.description,
        "category": complaint.category,
        "ai_category": complaint.ai_category,
        "ai_confidence": complaint.ai_confidence,
        "priority": complaint.priority.value,
        "status": complaint.status.value,
        "address": complaint.address,
        "latitude": complaint.latitude,
        "longitude": complaint.longitude,
        "citizen_id": complaint.citizen_id,
        "assigned_staff_id": complaint.assigned_staff_id,
        "citizen_name": citizen.name if citizen else "Citizen",
        "staff_name": staff.name if staff else None,
        "images": [
            {
                "id": image.id,
                "name": image.original_name,
                "url": f"/complaints/{complaint.id}/images/{image.id}",
            }
            for image in images
        ],
        "created_at": complaint.created_at.isoformat(),
        "updated_at": complaint.updated_at.isoformat(),
    }


def _complaints_for_user(db: Session, user: User):
    query = db.query(Complaint)
    if user.role == Role.CITIZEN:
        query = query.filter(Complaint.citizen_id == user.id)
    elif user.role == Role.STAFF:
        query = query.filter(Complaint.assigned_staff_id == user.id)
    return query


def _can_access(user: User, complaint: Complaint) -> bool:
    return (
        user.role == Role.ADMIN
        or complaint.citizen_id == user.id
        or complaint.assigned_staff_id == user.id
    )


def _schedule_updates(
    background_tasks: BackgroundTasks,
    complaint: Complaint,
    message: str,
) -> None:
    background_tasks.add_task(
        complaint_sockets.publish,
        complaint.id,
        complaint.citizen_id,
        complaint.assigned_staff_id,
    )
    background_tasks.add_task(notify_complaint, complaint.id, message)


@app.get("/health")
def health():
    return {"status": "ok", "service": "CivicFix API"}


@app.post("/auth/register")
def register(payload: Register, db: Session = Depends(get_db)):
    if db.query(User).filter(func.lower(User.email) == payload.email.lower()).first():
        raise HTTPException(409, "Email already registered")
    user = User(
        name=payload.name,
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        phone=payload.phone,
        role=Role.CITIZEN,
    )
    db.add(user)
    db.flush()
    record_audit(db, user, "account.registered", "user", user.id)
    db.commit()
    db.refresh(user)
    return {"access_token": token_for(user), "user": user_data(user)}


@app.post("/auth/login")
def login(payload: Login, db: Session = Depends(get_db)):
    user = db.query(User).filter(func.lower(User.email) == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    record_audit(db, user, "auth.login", "user", user.id)
    db.commit()
    return {"access_token": token_for(user), "user": user_data(user)}


@app.get("/auth/me")
def me(user: User = Depends(current_user)):
    return user_data(user)


@app.post("/complaints")
def create(
    payload: ComplaintIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    category, confidence = classify(payload.title + " " + payload.description)
    complaint = Complaint(
        complaint_number="CF-" + secrets.token_hex(4).upper(),
        title=payload.title,
        description=payload.description,
        category=payload.category,
        ai_category=category,
        ai_confidence=confidence,
        priority=Priority(priority(payload.title + " " + payload.description)),
        status=Status.SUBMITTED,
        address=payload.address,
        latitude=payload.latitude,
        longitude=payload.longitude,
        citizen_id=user.id,
    )
    db.add(complaint)
    db.flush()
    record_audit(db, user, "complaint.created", "complaint", complaint.id)
    db.commit()
    db.refresh(complaint)
    _schedule_updates(background_tasks, complaint, "A new report has been submitted.")
    return complaint_data(complaint, db)


@app.post("/complaints/duplicates")
def find_duplicates(
    payload: DuplicateCheck,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    candidates = (
        _complaints_for_user(db, user)
        .filter(Complaint.category == payload.category)
        .order_by(Complaint.created_at.desc())
        .limit(250)
        .all()
    )
    matches = []
    for candidate in candidates:
        title_score = similarity(payload.title, candidate.title)
        description_score = token_similarity(payload.description, candidate.description)
        score = round(title_score * 0.6 + description_score * 0.4, 3)
        if score >= 0.52:
            matches.append(
                {
                    "id": candidate.id,
                    "complaint_number": candidate.complaint_number,
                    "title": candidate.title,
                    "status": candidate.status.value,
                    "similarity": score,
                }
            )
    return sorted(matches, key=lambda match: match["similarity"], reverse=True)[:3]


@app.get("/complaints")
def list_complaints(
    search: str = "",
    status: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    query = _complaints_for_user(db, user)
    if search:
        query = query.filter(
            (Complaint.title.ilike(f"%{search}%"))
            | (Complaint.complaint_number.ilike(f"%{search}%"))
            | (Complaint.address.ilike(f"%{search}%"))
        )
    if status:
        try:
            query = query.filter(Complaint.status == Status(status))
        except ValueError as exc:
            raise HTTPException(400, "Invalid status") from exc
    return [
        complaint_data(complaint, db)
        for complaint in query.order_by(Complaint.created_at.desc()).limit(250).all()
    ]


@app.post("/complaints/{complaint_id}/images")
async def upload_image(
    complaint_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(404, "Complaint not found")
    if not _can_access(user, complaint):
        raise HTTPException(403, "You cannot add images to this report")
    image_count = (
        db.query(ImageAttachment)
        .filter(ImageAttachment.complaint_id == complaint.id)
        .count()
    )
    if image_count >= 5:
        raise HTTPException(400, "A report can have at most 5 images")

    content = await file.read(settings.max_image_bytes + 1)
    if len(content) > settings.max_image_bytes:
        raise HTTPException(413, "Image must be 5 MB or smaller")
    signatures = (
        (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
        (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
    )
    detected = next(
        ((mime, extension) for signature, mime, extension in signatures if content.startswith(signature)),
        None,
    )
    if detected is None and len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        detected = ("image/webp", ".webp")
    if not detected:
        raise HTTPException(415, "Choose a PNG, JPEG, or WebP image")

    mime_type, extension = detected
    key = save_image(content, extension)
    image = ImageAttachment(
        complaint_id=complaint.id,
        object_key=key,
        original_name=Path(file.filename or "image").name[:255],
        mime_type=mime_type,
    )
    try:
        db.add(image)
        db.flush()
        record_audit(db, user, "complaint.image_uploaded", "complaint", complaint.id)
        db.commit()
        db.refresh(image)
    except Exception:
        db.rollback()
        try:
            delete_image(key)
        except Exception:
            logger.exception("Could not remove failed image upload %s", key)
        raise
    return {"id": image.id, "name": image.original_name, "url": f"/complaints/{complaint.id}/images/{image.id}"}


@app.get("/complaints/{complaint_id}/images/{image_id}")
def get_image(
    complaint_id: int,
    image_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    complaint = db.get(Complaint, complaint_id)
    image = db.get(ImageAttachment, image_id)
    if not complaint or not image or image.complaint_id != complaint.id:
        raise HTTPException(404, "Image not found")
    if not _can_access(user, complaint):
        raise HTTPException(403, "You cannot view images for this report")
    return Response(
        content=read_image(image.object_key),
        media_type=image.mime_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@app.patch("/complaints/{complaint_id}/status")
def update_status(
    complaint_id: int,
    payload: StatusIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    complaint = db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(404, "Complaint not found")
    if user.role == Role.CITIZEN:
        raise HTTPException(403, "Citizens cannot update status")
    if user.role == Role.STAFF and complaint.assigned_staff_id != user.id:
        raise HTTPException(403, "Not assigned to you")
    try:
        complaint.status = Status(payload.status)
    except ValueError as exc:
        raise HTTPException(400, "Invalid status") from exc
    db.flush()
    record_audit(
        db,
        user,
        "complaint.status_updated",
        "complaint",
        complaint.id,
        {"status": complaint.status.value, "note": payload.note[:500]},
    )
    db.commit()
    db.refresh(complaint)
    _schedule_updates(
        background_tasks,
        complaint,
        f"Your report status changed to {complaint.status.value.replace('_', ' ').title()}.",
    )
    return complaint_data(complaint, db)


@app.patch("/complaints/{complaint_id}/assign")
def assign(
    complaint_id: int,
    payload: AssignIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(roles("ADMIN")),
):
    complaint = db.get(Complaint, complaint_id)
    staff = db.get(User, payload.staff_id)
    if not complaint:
        raise HTTPException(404, "Complaint not found")
    if not staff or staff.role != Role.STAFF:
        raise HTTPException(404, "Staff account not found")
    complaint.assigned_staff_id = staff.id
    if complaint.status in [Status.SUBMITTED, Status.UNDER_REVIEW]:
        complaint.status = Status.ASSIGNED
    db.flush()
    record_audit(
        db,
        user,
        "complaint.staff_assigned",
        "complaint",
        complaint.id,
        {"staff_id": staff.id},
    )
    db.commit()
    db.refresh(complaint)
    _schedule_updates(background_tasks, complaint, "A staff member has been assigned to your report.")
    return complaint_data(complaint, db)


@app.get("/staff")
def staff(db: Session = Depends(get_db), user: User = Depends(roles("ADMIN"))):
    return [user_data(member) for member in db.query(User).filter(User.role == Role.STAFF).all()]


@app.get("/admin/audit")
def audit_logs(
    limit: int = 100,
    db: Session = Depends(get_db),
    user: User = Depends(roles("ADMIN")),
):
    limit = min(max(limit, 1), 500)
    records = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": record.id,
            "actor_id": record.actor_id,
            "action": record.action,
            "entity_type": record.entity_type,
            "entity_id": record.entity_id,
            "details": record.details,
            "created_at": record.created_at.isoformat(),
        }
        for record in records
    ]


@app.get("/dashboard/summary")
def summary(db: Session = Depends(get_db), user: User = Depends(current_user)):
    query = _complaints_for_user(db, user)
    total = query.count()
    counts = {status.value: query.filter(Complaint.status == status).count() for status in Status}
    resolved = counts["RESOLVED"]
    return {
        "total": total,
        "resolved": resolved,
        "open": total - resolved - counts["REJECTED"],
        "resolution_rate": round(resolved * 100 / total, 1) if total else 0,
        "by_status": counts,
    }


@app.websocket("/ws/complaints")
async def complaint_updates(socket: WebSocket):
    offered_protocols = [
        value.strip()
        for value in socket.headers.get("sec-websocket-protocol", "").split(",")
    ]
    token = next(
        (value for value in offered_protocols if value and value != "civicfix"),
        "",
    )
    if "civicfix" not in offered_protocols or not token:
        await socket.close(code=4401, reason="Authentication required")
        return
    try:
        subject = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"]).get("sub")
        user_id = int(subject)
    except (jwt.PyJWTError, TypeError, ValueError):
        await socket.close(code=4401, reason="Invalid or expired session")
        return
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if not user:
            await socket.close(code=4401, reason="Account not found")
            return
        await complaint_sockets.connect(socket, user.id, user.role.value)
        while True:
            await socket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        complaint_sockets.disconnect(socket)
        db.close()
