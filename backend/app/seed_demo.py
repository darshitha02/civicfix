from app.database import SessionLocal
from app.config import settings
from app.models import User,Role
from app.security import hash_password
db=SessionLocal()
try:
    admin=db.query(User).filter_by(role=Role.ADMIN).order_by(User.id).first()
    email=settings.admin_email.strip().lower()
    existing=db.query(User).filter_by(email=email).first()
    if existing and (admin is None or existing.id!=admin.id):
        raise RuntimeError("ADMIN_EMAIL is already used by another account")
    if admin is None:
        if not settings.admin_password:
            raise RuntimeError("Set ADMIN_PASSWORD in backend/.env before creating the admin account")
        admin=User(name="CivicFix Administrator",email=email,password_hash=hash_password(settings.admin_password),role=Role.ADMIN)
        db.add(admin)
    else:
        admin.email=email
        if settings.admin_password:
            admin.password_hash=hash_password(settings.admin_password)

    staff=db.query(User).filter_by(role=Role.STAFF).order_by(User.id).first()
    staff_email=settings.staff_email.strip().lower()
    existing_staff_email=db.query(User).filter_by(email=staff_email).first()
    if existing_staff_email and (staff is None or existing_staff_email.id!=staff.id):
        raise RuntimeError("STAFF_EMAIL is already used by another account")
    if staff is None:
        if not settings.staff_password:
            raise RuntimeError("Set STAFF_PASSWORD in backend/.env before creating the staff account")
        staff=User(name="Field Staff Demo",email=staff_email,password_hash=hash_password(settings.staff_password),role=Role.STAFF)
        db.add(staff)
    else:
        staff.email=staff_email
        if settings.staff_password:
            staff.password_hash=hash_password(settings.staff_password)
    db.commit()
finally:
    db.close()
print(f"Demo users ready. Admin email: {settings.admin_email}; staff email: {settings.staff_email}")
