"""Email OTP flows: verified sign-up and forgot-password."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .mailer import MailerError, send_mail
from .models import EmailOTP, User
from .schemas import TokenOut
from .security import create_token, hash_password

router = APIRouter(prefix="/auth", tags=["Authentication"])

MAX_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60


class RegisterStartIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class VerifyIn(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class EmailIn(BaseModel):
    email: EmailStr


class ResetIn(VerifyIn):
    new_password: str = Field(min_length=8, max_length=128)


def _hash(email: str, code: str) -> str:
    return hmac.new(settings.jwt_secret_key.encode(), f"{email}:{code}".encode(), hashlib.sha256).hexdigest()


def _issue(db: Session, email: str, purpose: str, **extra) -> str:
    latest = db.scalar(
        select(EmailOTP).where(EmailOTP.email == email, EmailOTP.purpose == purpose).order_by(EmailOTP.created_at.desc())
    )
    if latest and (datetime.utcnow() - latest.created_at).total_seconds() < RESEND_COOLDOWN_SECONDS:
        wait = RESEND_COOLDOWN_SECONDS - int((datetime.utcnow() - latest.created_at).total_seconds())
        raise HTTPException(status_code=429, detail=f"Please wait {wait} seconds before requesting another code.")
    db.execute(delete(EmailOTP).where(EmailOTP.email == email, EmailOTP.purpose == purpose))
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(EmailOTP(
        email=email, purpose=purpose, code_hash=_hash(email, code), attempts=0,
        expires_at=datetime.utcnow() + timedelta(minutes=settings.otp_expire_minutes), **extra,
    ))
    db.commit()
    return code


def _send_code(email: str, code: str, purpose: str, name: str | None = None) -> None:
    mins = settings.otp_expire_minutes
    if purpose == "register":
        subject = f"{code} is your LeadPilot verification code"
        intro = "Welcome to LeadPilot! Use this code to verify your email and finish creating your account:"
    else:
        subject = f"{code} is your LeadPilot password reset code"
        intro = "We received a request to reset your LeadPilot password. Use this code to set a new one:"
    body = (
        f"Hi {name or 'there'},\n\n{intro}\n\n    {code}\n\n"
        f"The code expires in {mins} minutes. If you didn't request this, you can ignore this email.\n\n— LeadPilot"
    )
    try:
        send_mail(email, subject, body)
    except MailerError as e:
        raise HTTPException(status_code=502, detail=f"Couldn't send the verification email. {e}")


def _consume(db: Session, email: str, purpose: str, code: str) -> EmailOTP:
    otp = db.scalar(
        select(EmailOTP).where(EmailOTP.email == email, EmailOTP.purpose == purpose).order_by(EmailOTP.created_at.desc())
    )
    if not otp:
        raise HTTPException(status_code=400, detail="No code was requested for this email. Please request a new one.")
    if otp.expires_at < datetime.utcnow():
        db.delete(otp); db.commit()
        raise HTTPException(status_code=400, detail="This code has expired. Please request a new one.")
    if otp.attempts >= MAX_ATTEMPTS:
        db.delete(otp); db.commit()
        raise HTTPException(status_code=429, detail="Too many wrong attempts. Please request a new code.")
    if not hmac.compare_digest(otp.code_hash, _hash(email, code)):
        otp.attempts += 1
        db.commit()
        left = MAX_ATTEMPTS - otp.attempts
        raise HTTPException(status_code=400, detail=f"Incorrect code. {left} attempt{'s' if left != 1 else ''} left.")
    return otp


# ---------- Sign-up ----------

@router.post("/register/start")
def register_start(payload: RegisterStartIn, db: Session = Depends(get_db)):
    """Step 1 of sign-up: email a 6-digit code to verify the address."""
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists. Please sign in instead.")
    code = _issue(db, email, "register", name=payload.name.strip(), password_hash=hash_password(payload.password))
    _send_code(email, code, "register", payload.name.strip())
    return {"message": f"We sent a 6-digit code to {email}.", "expires_in": settings.otp_expire_minutes * 60}


@router.post("/register/resend")
def register_resend(payload: EmailIn, db: Session = Depends(get_db)):
    email = payload.email.lower()
    pending = db.scalar(select(EmailOTP).where(EmailOTP.email == email, EmailOTP.purpose == "register"))
    if not pending:
        raise HTTPException(status_code=400, detail="Your sign-up session expired. Please fill in the form again.")
    name, pw = pending.name, pending.password_hash
    code = _issue(db, email, "register", name=name, password_hash=pw)
    _send_code(email, code, "register", name)
    return {"message": f"A new code was sent to {email}.", "expires_in": settings.otp_expire_minutes * 60}


@router.post("/register/verify", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register_verify(payload: VerifyIn, db: Session = Depends(get_db)):
    """Step 2 of sign-up: check the code, create the account and sign in."""
    email = payload.email.lower()
    otp = _consume(db, email, "register", payload.code)
    if db.scalar(select(User).where(User.email == email)):
        db.delete(otp); db.commit()
        raise HTTPException(status_code=409, detail="An account with this email already exists. Please sign in instead.")
    user = User(name=otp.name or email.split("@")[0], email=email, password_hash=otp.password_hash)
    db.add(user)
    db.delete(otp)
    db.commit()
    db.refresh(user)
    return {"access_token": create_token(user), "user": user}


# ---------- Forgot password ----------

@router.post("/password/forgot")
def password_forgot(payload: EmailIn, db: Session = Depends(get_db)):
    """Email a reset code. Always returns the same message so it can't be used to discover accounts."""
    email = payload.email.lower()
    user = db.scalar(select(User).where(User.email == email))
    if user:
        code = _issue(db, email, "reset")
        _send_code(email, code, "reset", user.name)
    return {"message": f"If an account exists for {email}, a reset code has been sent.", "expires_in": settings.otp_expire_minutes * 60}


@router.post("/password/reset", response_model=TokenOut)
def password_reset(payload: ResetIn, db: Session = Depends(get_db)):
    email = payload.email.lower()
    otp = _consume(db, email, "reset", payload.code)
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        db.delete(otp); db.commit()
        raise HTTPException(status_code=400, detail="Account not found.")
    user.password_hash = hash_password(payload.new_password)
    db.delete(otp)
    db.commit()
    db.refresh(user)
    return {"access_token": create_token(user), "user": user}
