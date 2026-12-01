import enum
from datetime import datetime, timezone
from sqlalchemy import String, Text, DateTime, ForeignKey, Float, Enum, JSON
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base
def now(): return datetime.now(timezone.utc)
class Role(str, enum.Enum):
    CITIZEN="CITIZEN"; ADMIN="ADMIN"; STAFF="STAFF"
class Status(str, enum.Enum):
    SUBMITTED="SUBMITTED"; UNDER_REVIEW="UNDER_REVIEW"; ASSIGNED="ASSIGNED"; IN_PROGRESS="IN_PROGRESS"; RESOLVED="RESOLVED"; REJECTED="REJECTED"; REOPENED="REOPENED"
class Priority(str, enum.Enum):
    LOW="LOW"; MEDIUM="MEDIUM"; HIGH="HIGH"; CRITICAL="CRITICAL"
class User(Base):
    __tablename__="users"
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(120))
    email: Mapped[str]=mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str]=mapped_column(String(255))
    role: Mapped[Role]=mapped_column(Enum(Role), default=Role.CITIZEN)
    phone: Mapped[str|None]=mapped_column(String(32), nullable=True)
class Complaint(Base):
    __tablename__="complaints"
    id: Mapped[int]=mapped_column(primary_key=True)
    complaint_number: Mapped[str]=mapped_column(String(24), unique=True, index=True)
    title: Mapped[str]=mapped_column(String(180))
    description: Mapped[str]=mapped_column(Text)
    category: Mapped[str]=mapped_column(String(60))
    ai_category: Mapped[str]=mapped_column(String(60))
    ai_confidence: Mapped[float]=mapped_column(Float, default=0)
    priority: Mapped[Priority]=mapped_column(Enum(Priority), default=Priority.MEDIUM)
    status: Mapped[Status]=mapped_column(Enum(Status), default=Status.SUBMITTED)
    address: Mapped[str]=mapped_column(String(300))
    latitude: Mapped[float|None]=mapped_column(Float, nullable=True)
    longitude: Mapped[float|None]=mapped_column(Float, nullable=True)
    citizen_id: Mapped[int]=mapped_column(ForeignKey("users.id"))
    assigned_staff_id: Mapped[int|None]=mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now, onupdate=now)
class ImageAttachment(Base):
    __tablename__="image_attachments"
    id: Mapped[int]=mapped_column(primary_key=True)
    complaint_id: Mapped[int]=mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    object_key: Mapped[str]=mapped_column(String(500), unique=True)
    original_name: Mapped[str]=mapped_column(String(255))
    mime_type: Mapped[str]=mapped_column(String(80))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now)
class AuditLog(Base):
    __tablename__="audit_logs"
    id: Mapped[int]=mapped_column(primary_key=True)
    actor_id: Mapped[int|None]=mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str]=mapped_column(String(80), index=True)
    entity_type: Mapped[str]=mapped_column(String(80))
    entity_id: Mapped[int|None]=mapped_column(nullable=True, index=True)
    details: Mapped[dict]=mapped_column(JSON, default=dict)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=now, index=True)
