import hashlib, hmac, secrets
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from .config import settings
from .database import get_db
from .models import User
bearer=HTTPBearer(auto_error=False)
def hash_password(p):
    salt=secrets.token_bytes(16); d=hashlib.pbkdf2_hmac("sha256",p.encode(),salt,310000)
    return salt.hex()+":"+d.hex()
def verify_password(p, stored):
    try:
        s,h=stored.split(":"); d=hashlib.pbkdf2_hmac("sha256",p.encode(),bytes.fromhex(s),310000)
        return hmac.compare_digest(d.hex(),h)
    except Exception: return False
def token_for(u):
    exp=datetime.now(timezone.utc)+timedelta(minutes=settings.jwt_expire_minutes)
    return jwt.encode({"sub":str(u.id),"exp":exp},settings.jwt_secret,algorithm="HS256")
def current_user(c:HTTPAuthorizationCredentials=Depends(bearer), db:Session=Depends(get_db)):
    if not c: raise HTTPException(401,"Please sign in")
    try: uid=int(jwt.decode(c.credentials,settings.jwt_secret,algorithms=["HS256"])["sub"])
    except Exception: raise HTTPException(401,"Session expired; sign in again")
    u=db.get(User,uid)
    if not u: raise HTTPException(401,"Account not found")
    return u
def roles(*allowed):
    def check(u:User=Depends(current_user)):
        if u.role.value not in allowed: raise HTTPException(403,"Permission denied")
        return u
    return check
