from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import logging
import os
import secrets
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal

import jwt
from jwt import PyJWKClient
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Response, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import (Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, update,
                        case, cast, create_engine, func, or_, select, text)
from sqlalchemy.orm import (DeclarativeBase, Mapped, Session, joinedload, mapped_column,
                             relationship, selectinload, sessionmaker, aliased)

# Load backend/.env for local development. Render supplies these values as environment variables.
load_dotenv(Path(__file__).resolve().parent / ".env")
DATABASE_URL = os.getenv("DATABASE_URL", "")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
ALLOWED_USER_ID = os.getenv("ALLOWED_USER_ID", "")
SUPABASE_JWT_SECRET = os.getenv("SUPABASE_JWT_SECRET", "")

logger = logging.getLogger(__name__)

APP_TIME_ZONE = ZoneInfo("Asia/Colombo")


def app_now() -> datetime:
    """Return the current application-local time for user-entered event timestamps."""
    return datetime.now(APP_TIME_ZONE)
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing. Configure it in backend/.env or the hosting environment.")
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
if not SUPABASE_URL or not ALLOWED_USER_ID:
    raise RuntimeError("SUPABASE_URL and ALLOWED_USER_ID must be configured.")

# PostgreSQL is the only application database. No in-memory or local-file database fallback.
engine = create_engine(DATABASE_URL, pool_pre_ping=True,pool_size=5,max_overflow=2,pool_timeout=10,pool_recycle=1800, connect_args={"sslmode": "require"})
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
_jwks_client = PyJWKClient(f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json", cache_keys=True)

# ISO currency code -> number of decimal places. Extend this map if you need unusual currencies.
CURRENCY_SCALE = {"BIF": 0, "CLP": 0, "DJF": 0, "GNF": 0, "ISK": 0, "JPY": 0, "KMF": 0, "KRW": 0, "PYG": 0, "RWF": 0, "UGX": 0, "VND": 0, "VUV": 0, "XAF": 0, "XOF": 0, "XPF": 0, "BHD": 3, "IQD": 3, "JOD": 3, "KWD": 3, "LYD": 3, "OMR": 3, "TND": 3}

def scale(currency: str) -> int:
    return CURRENCY_SCALE.get(currency.upper(), 2)

def to_minor(amount: Decimal | str | int | float, currency: str) -> int:
    try:
        value = Decimal(str(amount))
    except InvalidOperation as exc:
        raise ValueError("Invalid monetary amount") from exc
    if not value.is_finite() or value <= 0:
        raise ValueError("Amount must be a positive finite number")
    factor = Decimal(10) ** scale(currency)
    minor = value * factor
    if minor != minor.to_integral_value():
        raise ValueError(f"{currency} supports at most {scale(currency)} decimal places")
    return int(minor)

def from_minor(amount: int, currency: str) -> str:
    return f"{Decimal(amount) / (Decimal(10) ** scale(currency)):.{scale(currency)}f}"

class Base(DeclarativeBase): pass

class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    currency: Mapped[str] = mapped_column(String(3), index=True)
    account_type: Mapped[str] = mapped_column(String(30), default="bank")
    opening_balance_minor: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    kind: Mapped[str] = mapped_column(String(12), default="both")
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    font_color: Mapped[str] = mapped_column(String(7), default="#334155")
    parent: Mapped["Category | None"] = relationship(remote_side="Category.id", backref="children")

class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    bg_color: Mapped[str] = mapped_column(String(7), default="#e8eefc")

class PaymentType(Base):
    __tablename__ = "payment_types"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    default_account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

class Transaction(Base):
    __tablename__ = "transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), index=True) # income or expense
    amount_minor: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), index=True)
    occurred_on: Mapped[date] = mapped_column(Date, index=True)
    occurred_time: Mapped[str] = mapped_column(String(5), default="12:00")
    description: Mapped[str] = mapped_column(String(250), default="")
    location: Mapped[str] = mapped_column(String(250), default="")
    payment_type_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    # Keep provenance even if the corresponding pending row is later deleted.
    source_pending_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    tags: Mapped[list[Tag]] = relationship(secondary="transaction_tags", order_by="TransactionTag.position", passive_deletes=True)
    account: Mapped[Account] = relationship()
    category: Mapped[Category | None] = relationship()

class TransactionTag(Base):
    __tablename__ = "transaction_tags"
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)

class Transfer(Base):
    __tablename__ = "transfers"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    destination_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    source_amount_minor: Mapped[int] = mapped_column(Integer)
    destination_amount_minor: Mapped[int] = mapped_column(Integer)
    source_currency: Mapped[str] = mapped_column(String(3))
    destination_currency: Mapped[str] = mapped_column(String(3))
    occurred_on: Mapped[date] = mapped_column(Date, index=True)
    occurred_time: Mapped[str] = mapped_column(String(5), default="12:00")
    description: Mapped[str] = mapped_column(String(250), default="")
    tags_text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class PendingPayment(Base):
    __tablename__ = "pending_payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    amount_minor: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), index=True)
    kind: Mapped[str] = mapped_column(String(10), default="expense", index=True)
    amount_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    account_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    due_on: Mapped[date] = mapped_column(Date, index=True)
    due_time: Mapped[str] = mapped_column(String(5), default="12:00")
    description: Mapped[str] = mapped_column(String(250), default="")
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    tags_text: Mapped[str] = mapped_column(Text, default="")
    completed_transaction_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    category: Mapped[Category | None] = relationship()

class ExchangeRate(Base):
    __tablename__ = "exchange_rates"
    __table_args__ = (UniqueConstraint("base_currency", "quote_currency", "rate_date", name="uq_fx_pair_date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    base_currency: Mapped[str] = mapped_column(String(3), index=True)
    quote_currency: Mapped[str] = mapped_column(String(3), index=True)
    rate_date: Mapped[date] = mapped_column(Date, index=True)
    rate: Mapped[str] = mapped_column(String(40)) # quote units per 1 base unit, exact decimal string

# The Supabase tables are provisioned explicitly in the project; the app does not
# create or mutate the production schema at startup.
app = FastAPI(title="My Finance API", version="2.0.0")

allowed_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://127.0.0.1:5173,http://localhost:5173"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
    max_age=600,
)

@app.middleware("http")
async def verify_supabase_session(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS":
        return await call_next(request)
    if not path.startswith("/api/") or path == "/api/health":
        return await call_next(request)
    if get_db in app.dependency_overrides:
        return await call_next(request)
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        return Response(content='{"detail":"Authentication required. Please sign in."}', status_code=401, media_type="application/json")
    token = authorization[7:].strip()
    try:
        if SUPABASE_JWT_SECRET:
            claims = jwt.decode(token, SUPABASE_JWT_SECRET, algorithms=["HS256"], audience="authenticated", issuer=f"{SUPABASE_URL}/auth/v1")
        else:
            signing_key = _jwks_client.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, signing_key, algorithms=["ES256", "RS256"], audience="authenticated", issuer=f"{SUPABASE_URL}/auth/v1")
        user_id = claims.get("sub")
        session_id = claims.get("session_id")
        if user_id != ALLOWED_USER_ID:
            raise HTTPException(status_code=403, detail="This account is not authorized to access My Finance.")
        if not session_id:
            raise HTTPException(status_code=401, detail="The sign-in session is missing a security identifier. Please sign in again.")

        with engine.begin() as conn:
            # Hash the default only when this account has no initialized PIN.
            pin_state = conn.execute(
                text("SELECT pin_hash FROM myfi_pin_security WHERE user_id = :user_id"),
                {"user_id": str(user_id)}
            ).mappings().first()
            if not pin_state or not pin_state["pin_hash"]:
                default_salt = secrets.token_hex(16)
                default_hash = _pin_digest("0000", default_salt)
                conn.execute(text("""
                    INSERT INTO myfi_pin_security (user_id, pin_salt, pin_hash)
                    VALUES (:user_id, :salt, :pin_hash)
                    ON CONFLICT (user_id) DO UPDATE
                    SET pin_salt = COALESCE(myfi_pin_security.pin_salt, EXCLUDED.pin_salt),
                        pin_hash = COALESCE(myfi_pin_security.pin_hash, EXCLUDED.pin_hash)
                """), {"user_id": str(user_id), "salt": default_salt, "pin_hash": default_hash})

            existing = conn.execute(
                text("SELECT revoked_at FROM myfi_auth_sessions WHERE session_id = :session_id AND user_id = :user_id"),
                {"session_id": str(session_id), "user_id": str(user_id)}
            ).mappings().first()
            security = conn.execute(
                text("SELECT failed_attempts, revoked_before, must_change_pin FROM myfi_pin_security WHERE user_id = :user_id"),
                {"user_id": str(user_id)}
            ).mappings().one()
            if existing:
                if existing["revoked_at"] is not None:
                    raise HTTPException(status_code=401, detail="This session was invalidated by a security change. Please sign in again.")
            else:
                issued_at = int(claims.get("iat", 0))
                revoked_before = security["revoked_before"]
                if revoked_before is not None and datetime.utcfromtimestamp(issued_at) < revoked_before.replace(tzinfo=None):
                    raise HTTPException(status_code=401, detail="This session was invalidated by a security change. Please sign in again.")
                if int(security["failed_attempts"]) >= 3:
                    conn.execute(text("""
                        UPDATE myfi_pin_security
                        SET failed_attempts = 0, must_change_pin = TRUE, updated_at = now()
                        WHERE user_id = :user_id
                    """), {"user_id": str(user_id)})
                conn.execute(text("""
                    INSERT INTO myfi_auth_sessions (session_id, user_id)
                    VALUES (:session_id, :user_id)
                    ON CONFLICT (session_id) DO NOTHING
                """), {"session_id": str(session_id), "user_id": str(user_id)})
            conn.execute(text("""
                UPDATE myfi_auth_sessions SET last_seen_at = now()
                WHERE session_id = :session_id AND user_id = :user_id AND revoked_at IS NULL
                  AND (last_seen_at IS NULL OR last_seen_at < now() - interval '5 minutes')
            """), {"session_id": str(session_id), "user_id": str(user_id)})
            must_change_pin = bool(conn.execute(
                text("SELECT must_change_pin FROM myfi_pin_security WHERE user_id = :user_id"),
                {"user_id": str(user_id)}
            ).scalar_one())
        request.state.auth_user_id = str(user_id)
        request.state.auth_session_id = str(session_id)
        request.state.must_change_pin = must_change_pin
        if must_change_pin and not (
            (request.method == "GET" and path == "/api/security/session")
            or (request.method == "GET" and path == "/api/security/pin")
            or (request.method == "POST" and path == "/api/security/pin")
        ):
            return Response(content='{"code":"PIN_CHANGE_REQUIRED","detail":"Set a new Accounts PIN before continuing."}', status_code=409, media_type="application/json")
    except HTTPException as exc:
        return Response(content=__import__("json").dumps({"detail": exc.detail}), status_code=exc.status_code, media_type="application/json")
    except Exception:
        return Response(content='{"detail":"Your session is invalid or expired. Please sign in again."}', status_code=401, media_type="application/json")
    return await call_next(request)

def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    currency: str = Field(min_length=3, max_length=3)
    account_type: str = "bank"
    opening_balance: str = "0"
    sort_order: int = 0
    @field_validator("currency")
    @classmethod
    def upper_currency(cls, v): return v.upper()

class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["income", "expense", "both"] = "both"
    parent_id: int | None = None
    font_color: str = "#334155"
    @field_validator("font_color")
    @classmethod
    def valid_font_color(cls, v):
        if not __import__("re").fullmatch(r"#[0-9a-fA-F]{6}", v): raise ValueError("Color must be a hex color like #334155")
        return v

class TagIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    bg_color: str = "#e8eefc"
    @field_validator("bg_color")
    @classmethod
    def valid_bg_color(cls, v):
        if not __import__("re").fullmatch(r"#[0-9a-fA-F]{6}", v): raise ValueError("Color must be a hex color like #e8eefc")
        return v

class TransactionIn(BaseModel):
    kind: Literal["income", "expense"]
    amount: str
    currency: str = Field(min_length=3, max_length=3)
    occurred_on: date
    occurred_time: str = "12:00"
    description: str = ""
    location: str = ""
    payment_type_id: int | None = None
    account_id: int
    category_id: int | None = None
    tags: list[str] = []
    @field_validator("currency")
    @classmethod
    def upper_currency(cls, v): return v.upper()
    @field_validator("occurred_time")
    @classmethod
    def valid_time(cls, v):
        try: return datetime.strptime(v, "%H:%M").strftime("%H:%M")
        except ValueError as exc: raise ValueError("Time must use HH:MM format") from exc

class PendingPaymentIn(BaseModel):
    amount: str
    kind: Literal["income", "expense"] = "expense"
    currency: str | None = None
    account_id: int | None = None
    due_on: date
    due_time: str = "12:00"
    description: str = ""
    category_id: int | None = None
    tags: list[str] = []
    @field_validator("currency")
    @classmethod
    def upper_currency(cls, v): return v.upper() if v else None
    @field_validator("due_time")
    @classmethod
    def valid_due_time(cls, v):
        try: return datetime.strptime(v, "%H:%M").strftime("%H:%M")
        except ValueError as exc: raise ValueError("Time must use HH:MM format") from exc

class PendingCompleteIn(BaseModel):
    account_id: int | None = None

class TransferIn(BaseModel):
    source_account_id: int
    destination_account_id: int
    source_amount: str
    destination_amount: str | None = None
    occurred_on: date
    occurred_time: str = "12:00"
    description: str = ""
    tags: list[str] = []
    @field_validator("occurred_time")
    @classmethod
    def valid_time(cls, v):
        try: return datetime.strptime(v, "%H:%M").strftime("%H:%M")
        except ValueError as exc: raise ValueError("Time must use HH:MM format") from exc
    @model_validator(mode="after")
    def distinct_accounts(self):
        if self.source_account_id == self.destination_account_id: raise ValueError("Source and destination must differ")
        return self

class ExchangeRateIn(BaseModel):
    base_currency: str = Field(min_length=3, max_length=3)
    quote_currency: str = Field(min_length=3, max_length=3)
    rate_date: date
    rate: str

class RestoreIn(BaseModel): confirm: bool = False

def account_out(a: Account, db: Session):
    income = db.scalar(select(func.coalesce(func.sum(Transaction.amount_minor), 0)).where(Transaction.account_id == a.id, Transaction.kind == "income")) or 0
    expense = db.scalar(select(func.coalesce(func.sum(Transaction.amount_minor), 0)).where(Transaction.account_id == a.id, Transaction.kind == "expense")) or 0
    outgoing = db.scalar(select(func.coalesce(func.sum(Transfer.source_amount_minor), 0)).where(Transfer.source_account_id == a.id)) or 0
    incoming = db.scalar(select(func.coalesce(func.sum(Transfer.destination_amount_minor), 0)).where(Transfer.destination_account_id == a.id)) or 0
    bal = a.opening_balance_minor + income - expense - outgoing + incoming
    transaction_count = db.scalar(select(func.count(Transaction.id)).where(Transaction.account_id == a.id)) or 0
    transfer_count = db.scalar(select(func.count(Transfer.id)).where(or_(Transfer.source_account_id == a.id, Transfer.destination_account_id == a.id))) or 0
    return {"id": a.id, "name": a.name, "currency": a.currency, "account_type": a.account_type, "sort_order": a.sort_order, "opening_balance": from_minor(a.opening_balance_minor, a.currency), "balance": from_minor(bal, a.currency), "has_records": bool(transaction_count or transfer_count)}

def transaction_out(t: Transaction):
    return {"id": t.id, "kind": t.kind, "amount": from_minor(t.amount_minor, t.currency), "currency": t.currency, "occurred_on": t.occurred_on.isoformat(), "occurred_time": t.occurred_time, "created_at": (t.created_at.isoformat() + "Z") if t.created_at else None, "description": t.description, "location": t.location or "", "payment_type_id": t.payment_type_id, "account_id": t.account_id, "account_name": t.account.name, "category_id": t.category_id, "category_name": (f"{t.category.parent.name} > {t.category.name}" if t.category.parent_id and t.category.parent else t.category.name) if t.category else "", "tags": [x.name for x in t.tags], "tag_colors": {x.name: x.bg_color for x in t.tags}, "category_font_color": t.category.font_color if t.category else "#334155"}

def get_or_create_tags(db: Session, names: list[str]) -> list[Tag]:
    result = []
    for raw in names:
        name = raw.strip()
        if not name: continue
        tag = db.scalar(select(Tag).where(func.lower(Tag.name) == name.lower()))
        if tag is None:
            tag = Tag(name=name[:50]); db.add(tag); db.flush()
        if tag not in result: result.append(tag)
    return result

def save_transaction_tag_order(db: Session, transaction: Transaction):
    """Persist the user-entered tag sequence for this transaction."""
    db.flush()
    for position, tag in enumerate(transaction.tags):
        db.execute(text("UPDATE transaction_tags SET position = :position WHERE transaction_id = :transaction_id AND tag_id = :tag_id"), {"position": position, "transaction_id": transaction.id, "tag_id": tag.id})
    db.flush()

def validate_transaction(db: Session, data: TransactionIn):
    account = db.get(Account, data.account_id)
    if data.payment_type_id is not None and not db.get(PaymentType, data.payment_type_id): raise HTTPException(404, "Payment type not found")
    if not account: raise HTTPException(404, "Account not found")
    if account.currency != data.currency: raise HTTPException(400, f"Account currency is {account.currency}; transaction currency must match")
    if data.category_id:
        cat = db.get(Category, data.category_id)
        if not cat: raise HTTPException(404, "Category not found")
        if cat.kind not in ("both", data.kind): raise HTTPException(400, "Category type does not match transaction")
    try: return to_minor(data.amount, data.currency)
    except ValueError as exc: raise HTTPException(422, str(exc)) from exc


class PinVerifyIn(BaseModel):
    pin: str = Field(pattern=r"^[0-9]{4}$")

class PinUpdateIn(BaseModel):
    pin: str = Field(pattern=r"^[0-9]{4}$")
    current_pin: str | None = Field(default=None, pattern=r"^[0-9]{4}$")
    recovery: bool = False

def _pin_digest(pin: str, salt_hex: str) -> str:
    return hashlib.scrypt(pin.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32).hex()

def _pin_matches(pin: str, salt_hex: str, expected_hash: str) -> bool:
    try:
        return hmac.compare_digest(_pin_digest(pin, salt_hex), expected_hash)
    except (ValueError, TypeError):
        return False


def _broadcast_session_invalidation(user_id: str, scope: Literal["all", "others"], source_session_id: str) -> bool:
    """Notify this user's authenticated MyFi clients to clear their local session and cached UI."""
    topic = f"myfi-security:{user_id}"
    payload = {
        "scope": scope,
        "source_session_id": source_session_id,
    }
    if scope == "others":
        payload["except_session_id"] = source_session_id
    try:
        # Database Broadcast uses a private Realtime topic. The RLS policy in the
        # companion migration permits only this user to subscribe to this topic.
        with engine.begin() as conn:
            conn.execute(
                text("""
                    SELECT realtime.send(
                        CAST(:payload AS jsonb),
                        'session_invalidated',
                        :topic,
                        TRUE
                    )
                """),
                {
                    "payload": json.dumps(payload, separators=(",", ":")),
                    "topic": topic,
                },
            )
        return True
    except Exception:
        # Session revocation is already committed independently. A Realtime
        # outage must never roll back or undo the security operation.
        logger.exception("Could not broadcast MyFi session invalidation for user %s", user_id)
        return False


@app.get("/api/security/session")
def get_myfi_session_status(request: Request):
    """Confirm that the authenticated Supabase session is still an active MyFi session."""
    return {
        "valid": True,
        "must_change_pin": bool(getattr(request.state, "must_change_pin", False)),
    }


@app.get("/api/security/pin")
def get_pin_security_status(request: Request):
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT pin_hash, failed_attempts, must_change_pin FROM myfi_pin_security WHERE user_id = :user_id"),
            {"user_id": request.state.auth_user_id}
        ).mappings().first()
    attempts = int(row["failed_attempts"]) if row else 0
    return {"configured": bool(row and row["pin_hash"]), "failed_attempts": attempts,
            "attempts_remaining": max(0, 3 - attempts), "must_change_pin": bool(row and row["must_change_pin"])}


@app.post("/api/security/pin/verify")
def verify_accounts_pin(payload: PinVerifyIn, request: Request):
    user_id = request.state.auth_user_id
    with engine.begin() as conn:
        row = conn.execute(
            text("SELECT pin_salt, pin_hash, failed_attempts, must_change_pin FROM myfi_pin_security WHERE user_id = :user_id FOR UPDATE"),
            {"user_id": user_id}
        ).mappings().first()
        if not row or not row["pin_hash"]:
            raise HTTPException(status_code=409, detail="The Accounts PIN has not been initialized.")
        if row["must_change_pin"]:
            raise HTTPException(status_code=409, detail="Set a new PIN before continuing.")
        failed = int(row["failed_attempts"])
        if failed >= 3:
            raise HTTPException(status_code=423, detail="PIN access is locked. Sign in again to restore access.")
        if _pin_matches(payload.pin, row["pin_salt"], row["pin_hash"]):
            return {"success": True, "attempts_remaining": max(0, 3 - failed), "locked": False}
        failed += 1
        conn.execute(text("UPDATE myfi_pin_security SET failed_attempts = :failed, updated_at = now() WHERE user_id = :user_id"),
                     {"failed": failed, "user_id": user_id})
        if failed >= 3:
            conn.execute(text("UPDATE myfi_auth_sessions SET revoked_at = now() WHERE user_id = :user_id AND revoked_at IS NULL"),
                         {"user_id": user_id})
            conn.execute(text("UPDATE myfi_pin_security SET revoked_before = date_trunc('second', now()), updated_at = now() WHERE user_id = :user_id"),
                         {"user_id": user_id})
    if failed >= 3:
        _broadcast_session_invalidation(user_id, "all", request.state.auth_session_id)
    return {"success": False, "attempts_remaining": max(0, 3 - failed), "locked": failed >= 3}


@app.post("/api/security/password/revoke-sessions")
def revoke_password_sessions(request: Request):
    """Invalidate every MyFi application session after a Supabase password change."""
    user_id = request.state.auth_user_id
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE myfi_auth_sessions SET revoked_at = now() WHERE user_id = :user_id AND revoked_at IS NULL"),
            {"user_id": user_id},
        )
        conn.execute(
            text("UPDATE myfi_pin_security SET revoked_before = now(), updated_at = now() WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
    _broadcast_session_invalidation(user_id, "all", request.state.auth_session_id)
    return {"success": True, "all_sessions_invalidated": True, "sign_in_required": True}


@app.post("/api/security/pin/reset")
def reset_accounts_pin(request: Request):
    user_id = request.state.auth_user_id
    with engine.begin() as conn:
        row = conn.execute(text("SELECT must_change_pin FROM myfi_pin_security WHERE user_id = :user_id FOR UPDATE"),
                           {"user_id": user_id}).mappings().one()
        if row["must_change_pin"]:
            raise HTTPException(status_code=409, detail="PIN recovery is already pending. Set your new PIN first.")
        conn.execute(text("UPDATE myfi_pin_security SET failed_attempts = 3, revoked_before = date_trunc('second', now()), updated_at = now() WHERE user_id = :user_id"),
                     {"user_id": user_id})
        conn.execute(text("UPDATE myfi_auth_sessions SET revoked_at = now() WHERE user_id = :user_id AND revoked_at IS NULL"),
                     {"user_id": user_id})
    _broadcast_session_invalidation(user_id, "all", request.state.auth_session_id)
    return {"success": True, "all_sessions_invalidated": True, "sign_in_required": True}


@app.post("/api/security/pin")
def update_accounts_pin(payload: PinUpdateIn, request: Request):
    user_id = request.state.auth_user_id
    current_session_id = request.state.auth_session_id
    salt = secrets.token_hex(16)
    pin_hash = _pin_digest(payload.pin, salt)
    with engine.begin() as conn:
        row = conn.execute(
            text("SELECT pin_salt, pin_hash, failed_attempts, must_change_pin FROM myfi_pin_security WHERE user_id = :user_id FOR UPDATE"),
            {"user_id": user_id}
        ).mappings().one()
        must_change_pin = bool(row["must_change_pin"])
        invalid_current_pin = False
        if payload.recovery:
            if not must_change_pin:
                raise HTTPException(status_code=409, detail="PIN recovery is not pending.")
        else:
            if must_change_pin:
                raise HTTPException(status_code=409, detail="Complete the required PIN recovery first.")
            if int(row["failed_attempts"]) >= 3:
                raise HTTPException(status_code=423, detail="PIN access is locked. Sign in again before changing the PIN.")
            if not payload.current_pin or not _pin_matches(payload.current_pin, row["pin_salt"], row["pin_hash"]):
                failed = min(3, int(row["failed_attempts"]) + 1)
                conn.execute(text("UPDATE myfi_pin_security SET failed_attempts = :failed, updated_at = now() WHERE user_id = :user_id"),
                             {"failed": failed, "user_id": user_id})
                if failed >= 3:
                    conn.execute(text("UPDATE myfi_auth_sessions SET revoked_at = now() WHERE user_id = :user_id AND revoked_at IS NULL"),
                                 {"user_id": user_id})
                    conn.execute(text("UPDATE myfi_pin_security SET revoked_before = date_trunc('second', now()), updated_at = now() WHERE user_id = :user_id"),
                                 {"user_id": user_id})
                invalid_current_pin = True
        if not invalid_current_pin:
            conn.execute(text("""
                UPDATE myfi_pin_security
                SET pin_salt = :salt, pin_hash = :pin_hash, must_change_pin = FALSE, updated_at = now()
                WHERE user_id = :user_id
            """), {"salt": salt, "pin_hash": pin_hash, "user_id": user_id})
            conn.execute(text("""
                UPDATE myfi_auth_sessions SET revoked_at = now()
                WHERE user_id = :user_id AND session_id <> :session_id AND revoked_at IS NULL
            """), {"user_id": user_id, "session_id": current_session_id})
            conn.execute(text("UPDATE myfi_pin_security SET revoked_before = date_trunc('second', now()), updated_at = now() WHERE user_id = :user_id"),
                         {"user_id": user_id})
    if invalid_current_pin:
        if failed >= 3:
            _broadcast_session_invalidation(user_id, "all", current_session_id)
            raise HTTPException(status_code=423, detail="Incorrect current PIN. All sessions have been signed out.")
        raise HTTPException(status_code=400, detail="The current PIN is incorrect.")
    _broadcast_session_invalidation(user_id, "others", current_session_id)
    return {"success": True, "other_sessions_invalidated": True, "accounts_locked": True}


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    # Include a real PostgreSQL round-trip; a live HTTP server alone is not enough
    # to establish that the cloud database connection is usable.
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ready"}

class PaymentTypeIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    default_account_id: int | None = None
    sort_order: int = 0

@app.get("/api/payment-types")
def list_payment_types(db: Session = Depends(get_db)):
    return [{"id": p.id, "name": p.name, "default_account_id": p.default_account_id, "sort_order": p.sort_order} for p in db.scalars(select(PaymentType).order_by(PaymentType.sort_order, PaymentType.name)).all()]

@app.post("/api/payment-types", status_code=201)
def create_payment_type(data: PaymentTypeIn, db: Session = Depends(get_db)):
    if data.default_account_id and not db.get(Account, data.default_account_id): raise HTTPException(404, "Default account not found")
    item = PaymentType(name=data.name.strip(), default_account_id=data.default_account_id, sort_order=data.sort_order); db.add(item)
    try: db.commit()
    except Exception as exc: db.rollback(); raise HTTPException(409, "Payment type already exists") from exc
    db.refresh(item); return {"id":item.id,"name":item.name,"default_account_id":item.default_account_id,"sort_order":item.sort_order}

@app.put("/api/payment-types/{item_id}")
def update_payment_type(item_id: int, data: PaymentTypeIn, db: Session = Depends(get_db)):
    item=db.get(PaymentType,item_id)
    if not item: raise HTTPException(404,"Payment type not found")
    if data.default_account_id and not db.get(Account,data.default_account_id): raise HTTPException(404,"Default account not found")
    item.name=data.name.strip(); item.default_account_id=data.default_account_id; item.sort_order=data.sort_order
    try: db.commit()
    except Exception as exc: db.rollback(); raise HTTPException(409,"Payment type already exists") from exc
    return {"id":item.id,"name":item.name,"default_account_id":item.default_account_id,"sort_order":item.sort_order}

@app.delete("/api/payment-types/{item_id}", status_code=204)
def delete_payment_type(item_id: int, db: Session = Depends(get_db)):
    item=db.get(PaymentType,item_id)
    if not item: raise HTTPException(404,"Payment type not found")
    for tx in db.scalars(select(Transaction).where(Transaction.payment_type_id==item_id)).all(): tx.payment_type_id=None
    db.delete(item); db.commit(); return Response(status_code=204)

@app.get("/api/accounts")
def accounts(db: Session = Depends(get_db)):
    """Return account balances using grouped aggregates instead of four queries per account."""
    items = db.scalars(select(Account).order_by(Account.sort_order, Account.name)).all()
    if not items:
        return []

    account_ids = [item.id for item in items]
    transaction_totals = db.execute(
        select(Transaction.account_id, Transaction.kind, func.coalesce(func.sum(Transaction.amount_minor), 0))
        .where(Transaction.account_id.in_(account_ids))
        .group_by(Transaction.account_id, Transaction.kind)
    ).all()
    outgoing_totals = dict(db.execute(
        select(Transfer.source_account_id, func.coalesce(func.sum(Transfer.source_amount_minor), 0))
        .where(Transfer.source_account_id.in_(account_ids))
        .group_by(Transfer.source_account_id)
    ).all())
    incoming_totals = dict(db.execute(
        select(Transfer.destination_account_id, func.coalesce(func.sum(Transfer.destination_amount_minor), 0))
        .where(Transfer.destination_account_id.in_(account_ids))
        .group_by(Transfer.destination_account_id)
    ).all())

    totals = {}
    for account_id, kind, amount in transaction_totals:
        totals.setdefault(account_id, {})[kind] = int(amount or 0)

    result = []
    for account in items:
        account_totals = totals.get(account.id, {})
        balance = (account.opening_balance_minor
                   + account_totals.get("income", 0)
                   - account_totals.get("expense", 0)
                   - int(outgoing_totals.get(account.id, 0) or 0)
                   + int(incoming_totals.get(account.id, 0) or 0))
        result.append({
            "id": account.id, "name": account.name, "currency": account.currency,
            "account_type": account.account_type, "sort_order": account.sort_order,
            "opening_balance": from_minor(account.opening_balance_minor, account.currency),
            "balance": from_minor(balance, account.currency),
        })
    return result

def account_opening_minor(data: AccountIn) -> int:
    if not data.currency.isalpha(): raise HTTPException(422, "Currency must be an ISO-style 3-letter code")
    try: opening = 0 if Decimal(data.opening_balance) == 0 else int((Decimal(data.opening_balance) * (Decimal(10) ** scale(data.currency))).to_integral_exact())
    except Exception: raise HTTPException(422, "Invalid opening balance")
    if opening < 0: raise HTTPException(422, "Opening balance cannot be negative")
    return opening

@app.post("/api/accounts", status_code=201)
def create_account(data: AccountIn, db: Session = Depends(get_db)):
    opening = account_opening_minor(data)
    a = Account(name=data.name.strip(), currency=data.currency, account_type=data.account_type, opening_balance_minor=opening, sort_order=data.sort_order)
    db.add(a)
    try: db.commit()
    except Exception as exc: db.rollback(); raise HTTPException(409, "Account name already exists") from exc
    db.refresh(a); return account_out(a, db)

@app.put("/api/accounts/{account_id}")
def update_account(account_id: int, data: AccountIn, db: Session = Depends(get_db)):
    a = db.get(Account, account_id)
    if not a: raise HTTPException(404, "Account not found")
    has_records = bool(db.scalar(select(func.count()).select_from(Transaction).where(Transaction.account_id == account_id)) or db.scalar(select(func.count()).select_from(Transfer).where(or_(Transfer.source_account_id == account_id, Transfer.destination_account_id == account_id))))
    if has_records and data.currency != a.currency:
        raise HTTPException(409, "Currency cannot be changed while this account has transactions or transfers")
    a.name = data.name.strip(); a.currency = data.currency; a.account_type = data.account_type; a.opening_balance_minor = account_opening_minor(data); a.sort_order = data.sort_order
    try: db.commit()
    except Exception as exc: db.rollback(); raise HTTPException(409, "Account name already exists") from exc
    db.refresh(a); return account_out(a, db)

@app.delete("/api/accounts/{account_id}", status_code=204)
def delete_account(account_id: int, db: Session = Depends(get_db)):
    a = db.get(Account, account_id)
    if not a: raise HTTPException(404, "Account not found")
    transaction_count = db.scalar(select(func.count()).select_from(Transaction).where(Transaction.account_id == account_id)) or 0
    transfer_count = db.scalar(select(func.count()).select_from(Transfer).where(or_(Transfer.source_account_id == account_id, Transfer.destination_account_id == account_id))) or 0
    if transaction_count or transfer_count:
        raise HTTPException(409, "This account has records. Reassign or delete its transactions and transfers before deleting the account; records have not been changed.")
    db.execute(update(PendingPayment).where(PendingPayment.account_id == account_id).values(account_id=None))
    db.execute(update(PaymentType).where(PaymentType.default_account_id == account_id).values(default_account_id=None))
    db.delete(a); db.commit(); return Response(status_code=204)

def category_out(c: Category, db: Session):
    parent = db.get(Category, c.parent_id) if c.parent_id else None
    # Main-category counts include records assigned directly to the category or any child.
    category_ids = [c.id]
    if c.parent_id is None:
        category_ids.extend(db.scalars(select(Category.id).where(Category.parent_id == c.id)).all())
    transaction_count = db.scalar(select(func.count()).select_from(Transaction).where(Transaction.category_id.in_(category_ids))) or 0
    pending_count = db.scalar(select(func.count()).select_from(PendingPayment).where(PendingPayment.category_id.in_(category_ids))) or 0
    record_count = transaction_count + pending_count
    return {"id": c.id, "name": c.name, "kind": c.kind, "parent_id": c.parent_id,
            "font_color": c.font_color, "full_name": f"{parent.name} > {c.name}" if parent else c.name,
            "record_count": record_count}

@app.get("/api/categories")
def categories(db: Session = Depends(get_db)):
    """Build category labels and counts in a fixed number of database round-trips."""
    items = db.scalars(select(Category).order_by(Category.name)).all()
    if not items:
        return []

    by_id = {item.id: item for item in items}
    children_by_parent: dict[int, list[int]] = {}
    for item in items:
        if item.parent_id is not None:
            children_by_parent.setdefault(item.parent_id, []).append(item.id)

    category_ids = list(by_id)
    transaction_counts = dict(db.execute(
        select(Transaction.category_id, func.count())
        .where(Transaction.category_id.in_(category_ids))
        .group_by(Transaction.category_id)
    ).all())
    pending_counts = dict(db.execute(
        select(PendingPayment.category_id, func.count())
        .where(PendingPayment.category_id.in_(category_ids))
        .group_by(PendingPayment.category_id)
    ).all())

    result = []
    for item in items:
        parent = by_id.get(item.parent_id)
        count_ids = [item.id]
        if item.parent_id is None:
            count_ids.extend(children_by_parent.get(item.id, []))
        record_count = sum(
            int(transaction_counts.get(category_id, 0) or 0)
            + int(pending_counts.get(category_id, 0) or 0)
            for category_id in count_ids
        )
        result.append({
            "id": item.id, "name": item.name, "kind": item.kind,
            "parent_id": item.parent_id, "font_color": item.font_color,
            "full_name": f"{parent.name} > {item.name}" if parent else item.name,
            "record_count": record_count,
        })
    return result

@app.post("/api/categories", status_code=201)
def create_category(data: CategoryIn, db: Session = Depends(get_db)):
    name = data.name.strip()
    if data.parent_id:
        parent = db.get(Category, data.parent_id)
        if not parent: raise HTTPException(404, "Parent category not found")
        if parent.parent_id is not None: raise HTTPException(400, "Only one subcategory level is supported")
        if data.kind not in (parent.kind, "both") and parent.kind != "both": raise HTTPException(400, "Subcategory type must match its parent")
    c = Category(name=name, kind=data.kind, parent_id=data.parent_id, font_color=data.font_color); db.add(c)
    try: db.commit()
    except Exception as exc: db.rollback(); raise HTTPException(409, "Category name already exists") from exc
    db.refresh(c); return category_out(c, db)

@app.put("/api/categories/{category_id}")
def update_category(category_id: int, data: CategoryIn, db: Session = Depends(get_db)):
    c = db.get(Category, category_id)
    if not c: raise HTTPException(404, "Category not found")
    if data.parent_id == category_id: raise HTTPException(400, "A category cannot be its own parent")
    if data.parent_id and db.scalar(select(func.count()).select_from(Category).where(Category.parent_id == category_id)):
        raise HTTPException(400, "A category with subcategories cannot become a subcategory")
    if data.parent_id:
        parent = db.get(Category, data.parent_id)
        if not parent: raise HTTPException(404, "Parent category not found")
        if parent.parent_id is not None: raise HTTPException(400, "Only one subcategory level is supported")
    c.name=data.name.strip(); c.kind=data.kind; c.parent_id=data.parent_id; c.font_color=data.font_color
    try: db.commit()
    except Exception as exc: db.rollback(); raise HTTPException(409, "Category name already exists") from exc
    db.refresh(c); return category_out(c, db)

@app.delete("/api/categories/{category_id}", status_code=204)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    c = db.get(Category, category_id)
    if not c: raise HTTPException(404, "Category not found")
    # Keep transactions intact; clear their category. If a parent is deleted,
    # promote its subcategories to main categories rather than deleting them.
    db.execute(update(Transaction).where(Transaction.category_id == category_id).values(category_id=None))
    db.execute(update(PendingPayment).where(PendingPayment.category_id == category_id).values(category_id=None))
    db.execute(update(Category).where(Category.parent_id == category_id).values(parent_id=None))
    db.delete(c); db.commit(); return Response(status_code=204)

@app.get("/api/tags")
def tags(db: Session = Depends(get_db)):
    """Count tag usage with grouped SQL and lightweight text-column reads."""
    items = db.scalars(select(Tag).order_by(Tag.name)).all()
    if not items:
        return []

    tag_ids = [item.id for item in items]
    transaction_counts = dict(db.execute(
        select(TransactionTag.tag_id, func.count())
        .where(TransactionTag.tag_id.in_(tag_ids))
        .group_by(TransactionTag.tag_id)
    ).all())
    names_by_key = {item.name.casefold(): item.id for item in items}
    transfer_counts = {item.id: 0 for item in items}
    pending_counts = {item.id: 0 for item in items}

    for (tags_text,) in db.execute(select(Transfer.tags_text)).all():
        used = {name.strip().casefold() for name in (tags_text or "").split("\n") if name.strip()}
        for name in used:
            tag_id = names_by_key.get(name)
            if tag_id is not None:
                transfer_counts[tag_id] += 1
    for (tags_text,) in db.execute(select(PendingPayment.tags_text)).all():
        used = {name.strip().casefold() for name in (tags_text or "").split("\n") if name.strip()}
        for name in used:
            tag_id = names_by_key.get(name)
            if tag_id is not None:
                pending_counts[tag_id] += 1

    return [{
        "id": item.id, "name": item.name, "bg_color": item.bg_color,
        "record_count": int(transaction_counts.get(item.id, 0) or 0)
                        + transfer_counts[item.id] + pending_counts[item.id],
    } for item in items]

@app.post("/api/tags", status_code=201)
def create_tag(data: TagIn, db: Session = Depends(get_db)):
    name = data.name.strip()
    existing = db.scalar(select(Tag).where(func.lower(Tag.name) == name.lower()))
    if existing:
        existing.bg_color=data.bg_color; db.commit(); db.refresh(existing)
        return {"id": existing.id, "name": existing.name, "bg_color": existing.bg_color}
    item = Tag(name=name, bg_color=data.bg_color); db.add(item); db.commit(); db.refresh(item)
    return {"id": item.id, "name": item.name, "bg_color": item.bg_color}

@app.put("/api/tags/{tag_id}")
def update_tag(tag_id: int, data: TagIn, db: Session = Depends(get_db)):
    item = db.get(Tag, tag_id)
    if not item: raise HTTPException(404, "Tag not found")
    old_name = item.name
    new_name = data.name.strip()
    item.name=new_name; item.bg_color=data.bg_color
    for transfer in db.scalars(select(Transfer)).all():
        transfer.tags_text = "\n".join(new_name if name.casefold() == old_name.casefold() else name for name in (transfer.tags_text or "").split("\n") if name)
    for pending in db.scalars(select(PendingPayment)).all():
        pending.tags_text = "\n".join(new_name if name.casefold() == old_name.casefold() else name for name in (pending.tags_text or "").split("\n") if name)
    try: db.commit()
    except Exception as exc: db.rollback(); raise HTTPException(409, "Tag name already exists") from exc
    db.refresh(item); return {"id": item.id, "name": item.name, "bg_color": item.bg_color}

@app.delete("/api/tags/{tag_id}", status_code=204)
def delete_tag(tag_id: int, db: Session = Depends(get_db)):
    item = db.get(Tag, tag_id)
    if not item: raise HTTPException(404, "Tag not found")
    db.execute(text("DELETE FROM transaction_tags WHERE tag_id = :tag_id"), {"tag_id": tag_id})
    # Transfers store tag names as text, so remove this tag there too without
    # touching the transfer record itself.
    for transfer in db.scalars(select(Transfer)).all():
        transfer.tags_text = "\n".join(name for name in (transfer.tags_text or "").split("\n") if name.casefold() != item.name.casefold())
    for pending in db.scalars(select(PendingPayment)).all():
        pending.tags_text = "\n".join(name for name in (pending.tags_text or "").split("\n") if name.casefold() != item.name.casefold())
    db.delete(item); db.commit(); return Response(status_code=204)

@app.get("/api/transactions")
def list_transactions(
    q: str = "", date_from: date | None = None, date_to: date | None = None,
    min_amount: str | None = None, max_amount: str | None = None,
    sort_by: str = "date", sort_direction: str = "desc", group_by: str = "none",
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Return a page from one globally ordered transaction + transfer result set."""
    currencies = db.scalars(select(Transaction.currency).distinct()).all()
    transfer_currencies = db.scalars(select(Transfer.source_currency).distinct()).all()
    transfer_destination_currencies = db.scalars(select(Transfer.destination_currency).distinct()).all()
    def major_amount(column, currency_column, codes):
        divisor_cases = [(currency_column == code, Decimal(10) ** scale(code)) for code in codes]
        divisor = case(*divisor_cases, else_=Decimal(100)) if divisor_cases else Decimal(100)
        return cast(column, Numeric) / divisor
    tx_amount = major_amount(Transaction.amount_minor, Transaction.currency, currencies)
    tr_amount = major_amount(Transfer.source_amount_minor, Transfer.source_currency, transfer_currencies)
    tr_destination_amount = major_amount(Transfer.destination_amount_minor, Transfer.destination_currency, transfer_destination_currencies)
    tx_filters, tr_filters = [], []
    if date_from:
        tx_filters.append(Transaction.occurred_on >= date_from); tr_filters.append(Transfer.occurred_on >= date_from)
    if date_to:
        tx_filters.append(Transaction.occurred_on <= date_to); tr_filters.append(Transfer.occurred_on <= date_to)
    for raw, operator in ((min_amount, "min"), (max_amount, "max")):
        if raw not in (None, ""):
            try:
                value = Decimal(raw)
                if not value.is_finite() or value < 0: raise ValueError()
            except (InvalidOperation, ValueError):
                raise HTTPException(422, f"Enter a valid {operator}imum amount")
            tx_filters.append(tx_amount >= value if operator == "min" else tx_amount <= value)
            tr_filters.append(tr_amount >= value if operator == "min" else tr_amount <= value)
    if min_amount not in (None, "") and max_amount not in (None, "") and Decimal(min_amount) > Decimal(max_amount):
        raise HTTPException(422, "Minimum amount cannot exceed maximum amount")
    needle = q.strip()
    if needle:
        uid_type, separator, uid_value = needle.upper().partition("-")
        uid_query = bool(separator and uid_type in {"INC", "EXP", "TRF"} and uid_value.isdigit())
        if uid_query:
            record_id = int(uid_value)
            if uid_type == "TRF":
                tr_filters.append(Transfer.id == record_id)
                tx_filters.append(Transaction.id == -1)
            else:
                tx_filters.extend((Transaction.id == record_id, Transaction.kind == ("income" if uid_type == "INC" else "expense")))
                tr_filters.append(Transfer.id == -1)
        elif needle.upper() in {"INC", "EXP", "TRF", "TRANSFER", "TRANSFERS"}:
            prefix = needle.upper()
            if prefix in {"TRF", "TRANSFER", "TRANSFERS"}:
                tx_filters.append(Transaction.id == -1)
            else:
                tx_filters.append(Transaction.kind == ("income" if prefix == "INC" else "expense"))
                tr_filters.append(Transfer.id == -1)
        else:
            like = f"%{needle}%"
            tx_filters.append(or_(
                Transaction.description.ilike(like), Transaction.location.ilike(like),
                Transaction.kind.ilike(like), cast(Transaction.id, String).ilike(like),
                cast(Transaction.occurred_on, String).ilike(like), Transaction.occurred_time.ilike(like),
                Transaction.currency.ilike(like), cast(tx_amount, String).ilike(like),
                Transaction.account.has(Account.name.ilike(like)),
                Transaction.category.has(or_(Category.name.ilike(like), Category.parent.has(Category.name.ilike(like)))),
                Transaction.tags.any(Tag.name.ilike(like)),
            ))
            tr_filters.append(or_(
                Transfer.description.ilike(like), cast(Transfer.id, String).ilike(like),
                cast(Transfer.occurred_on, String).ilike(like), Transfer.occurred_time.ilike(like),
                Transfer.source_currency.ilike(like), Transfer.destination_currency.ilike(like),
                cast(tr_amount, String).ilike(like), cast(tr_destination_amount, String).ilike(like),
                Transfer.tags_text.ilike(like),
                Transfer.source_account_id.in_(select(Account.id).where(Account.name.ilike(like))),
                Transfer.destination_account_id.in_(select(Account.id).where(Account.name.ilike(like))),
            ))
    safe_sort = sort_by if sort_by in {"date","id","type","description","account","amount"} else "date"
    safe_group = group_by if group_by in {"none","type","month","category","account"} else "none"
    desc = sort_direction.lower() != "asc"
    source_account, destination_account = aliased(Account), aliased(Account)
    tx_sort = {
        "date": (Transaction.occurred_on, Transaction.occurred_time),
        "id": (Transaction.kind, Transaction.id), "type": (Transaction.kind,),
        "description": (func.lower(func.coalesce(Transaction.description, Transaction.kind)),),
        "account": (func.lower(select(Account.name).where(Account.id == Transaction.account_id).scalar_subquery()),),
        "amount": (tx_amount,),
    }[safe_sort]
    tr_sort = {
        "date": (Transfer.occurred_on, Transfer.occurred_time),
        "id": (Transfer.id,), "type": (func.lower("transfer"),),
        "description": (func.lower(func.coalesce(Transfer.description, "transfer")),),
        "account": (func.lower(select(source_account.name).where(source_account.id == Transfer.source_account_id).scalar_subquery()),),
        "amount": (tr_amount,),
    }[safe_sort]
    order = lambda cols: [col.desc() if desc else col.asc() for col in cols]
    tx_category_alias, tx_parent_alias = aliased(Category), aliased(Category)
    tx_category_group = select(func.lower(case(
        (tx_parent_alias.name.is_not(None), func.concat(tx_parent_alias.name, " > ", tx_category_alias.name)),
        else_=tx_category_alias.name,
    ))).select_from(tx_category_alias).outerjoin(tx_parent_alias, tx_category_alias.parent_id == tx_parent_alias.id).where(tx_category_alias.id == Transaction.category_id).scalar_subquery()
    tx_group_sort = {
        "type": func.lower(Transaction.kind),
        "month": func.to_char(Transaction.occurred_on, "YYYY-MM"),
        "category": func.coalesce(tx_category_group, "uncategorized"),
        "account": func.lower(select(Account.name).where(Account.id == Transaction.account_id).scalar_subquery()),
    }
    group_source_account, group_destination_account = aliased(Account), aliased(Account)
    transfer_account_group = select(func.lower(func.concat(group_source_account.name, " → ", group_destination_account.name))) \
        .select_from(group_source_account).join(group_destination_account, group_destination_account.id == Transfer.destination_account_id) \
        .where(group_source_account.id == Transfer.source_account_id).scalar_subquery()
    tr_group_sort = {
        "type": func.lower("transfer"),
        "month": func.to_char(Transfer.occurred_on, "YYYY-MM"),
        "category": func.lower("transfer"),
        "account": transfer_account_group,
    }
    tx_group_order = [tx_group_sort[safe_group].asc()] if safe_group != "none" else []
    tr_group_order = [tr_group_sort[safe_group].asc()] if safe_group != "none" else []
    needed = (page - 1) * page_size + page_size
    tx_stmt = select(Transaction).options(
        joinedload(Transaction.account), joinedload(Transaction.category).joinedload(Category.parent),
        selectinload(Transaction.tags),
    ).where(*tx_filters)
    tr_stmt = select(Transfer, source_account.name, destination_account.name).join(
        source_account, Transfer.source_account_id == source_account.id
    ).join(destination_account, Transfer.destination_account_id == destination_account.id).where(*tr_filters)
    tx_count = int(db.scalar(select(func.count(Transaction.id)).where(*tx_filters)) or 0)
    tr_count = int(db.scalar(select(func.count(Transfer.id)).select_from(Transfer).join(source_account, Transfer.source_account_id == source_account.id).join(destination_account, Transfer.destination_account_id == destination_account.id).where(*tr_filters)) or 0)
    tx_rows = db.scalars(tx_stmt.order_by(*tx_group_order, *order(tx_sort), *order((Transaction.occurred_on, Transaction.occurred_time, Transaction.id))).limit(needed)).unique().all()
    tr_rows = db.execute(tr_stmt.order_by(*tr_group_order, *order(tr_sort), *order((Transfer.occurred_on, Transfer.occurred_time, Transfer.id))).limit(needed)).all()
    tx_ids = [item.id for item in tx_rows]
    linked_ids = set(db.scalars(select(PendingPayment.completed_transaction_id)
        .where(PendingPayment.completed_transaction_id.in_(tx_ids))).all()) if tx_ids else set()
    result = []
    for item in tx_rows:
        row = transaction_out(item); row["is_pending_origin"] = item.id in linked_ids; result.append(row)
    transfer_tag_names = {name.strip() for transfer, _, _ in tr_rows
        for name in (transfer.tags_text or "").split("\n") if name.strip()}
    tag_colors = {}
    if transfer_tag_names:
        tag_colors = {item.name.casefold(): item.bg_color for item in db.scalars(
            select(Tag).where(func.lower(Tag.name).in_([name.casefold() for name in transfer_tag_names]))).all()}
    for transfer, source_name, destination_name in tr_rows:
        names = [name for name in (transfer.tags_text or "").split("\n") if name]
        result.append({
            "id": transfer.id, "record_type": "transfer", "kind": "transfer",
            "amount": from_minor(transfer.source_amount_minor, transfer.source_currency),
            "currency": transfer.source_currency, "occurred_on": transfer.occurred_on.isoformat(),
            "created_at": (transfer.created_at.isoformat() + "Z") if transfer.created_at else None,
            "occurred_time": transfer.occurred_time, "description": transfer.description,
            "account_id": transfer.source_account_id, "account_name": source_name,
            "category_id": None, "category_name": "Transfer", "category_font_color": "#64748b",
            "tags": names, "tag_colors": {name: tag_colors[name.casefold()] for name in names if name.casefold() in tag_colors},
            "source_account_id": transfer.source_account_id, "destination_account_id": transfer.destination_account_id,
            "source_amount": from_minor(transfer.source_amount_minor, transfer.source_currency),
            "destination_amount": from_minor(transfer.destination_amount_minor, transfer.destination_currency),
            "source_currency": transfer.source_currency, "destination_currency": transfer.destination_currency,
            "destination_account_name": destination_name,
        })
    def row_key(row):
        if safe_sort == "date": key = (row["occurred_on"], row.get("occurred_time") or "00:00")
        elif safe_sort == "id": key = (("INC" if row["kind"] == "income" else "EXP" if row["kind"] == "expense" else "TRF") + "-" + str(row["id"]).zfill(6),)
        elif safe_sort == "type": key = (row["kind"].lower(),)
        elif safe_sort == "description": key = ((row.get("description") or row["kind"]).lower(),)
        elif safe_sort == "account": key = ((row.get("account_name") or "").lower(),)
        else: key = (Decimal(str(row.get("source_amount") if row["kind"] == "transfer" else row["amount"])),)
        return key + (row["occurred_on"], row.get("occurred_time") or "00:00", row["id"], row["kind"])
    result.sort(key=row_key, reverse=desc)
    if safe_group != "none":
        def group_key(row):
            if safe_group == "type": value = row["kind"]
            elif safe_group == "month": value = row["occurred_on"][:7]
            elif safe_group == "category": value = row.get("category_name") or "Uncategorized"
            else: value = f'{row.get("account_name") or ""} → {row.get("destination_account_name")}' if row["kind"] == "transfer" else (row.get("account_name") or "")
            return value.casefold()
        result.sort(key=group_key)
    total = tx_count + tr_count
    offset = (page - 1) * page_size
    return {"items": result[offset:offset + page_size], "total": total, "page": page,
        "page_size": page_size, "total_pages": (total + page_size - 1) // page_size}

def pending_out(item: PendingPayment, db: Session | None = None):
    cat = item.category
    account = db.get(Account, item.account_id) if db and item.account_id else None
    category_name = (f"{cat.parent.name} > {cat.name}" if cat and cat.parent_id and cat.parent else cat.name) if cat else ""
    amount = item.amount_value if item.amount_value is not None else from_minor(item.amount_minor, item.currency)
    prefix = "INC" if item.kind == "income" else "EXP"
    return {"id": item.id, "amount": amount, "currency": item.currency if item.amount_value is None or item.account_id else None,
            "account_id": item.account_id, "account_name": account.name if account else None,
            "kind": item.kind or "expense", "due_on": item.due_on.isoformat(), "due_time": item.due_time, "description": item.description,
            "category_id": item.category_id, "category_name": category_name,
            "tags": [x for x in (item.tags_text or "").split("\n") if x],
            "completed_transaction_id": item.completed_transaction_id,
            "transaction_record_id": f"{prefix}-{item.completed_transaction_id:06d}" if item.completed_transaction_id else None}

def validate_pending(db: Session, data: PendingPaymentIn) -> tuple[int, str | None]:
    if data.account_id is not None:
        account = db.get(Account, data.account_id)
        if not account: raise HTTPException(404, "Select a valid account")
        if account.account_type.lower() == "investment": raise HTTPException(400, "Investment accounts cannot be used for pending transactions")
        if data.currency and data.currency.upper() != account.currency:
            raise HTTPException(400, f"The selected account uses {account.currency}; the pending amount currency must match")
    if data.category_id:
        cat = db.get(Category, data.category_id)
        if not cat: raise HTTPException(404, "Category not found")
        if cat.kind not in ("both", data.kind): raise HTTPException(400, f"Pending {data.kind} category must be a {data.kind} category")
    try:
        if data.currency:
            return to_minor(data.amount, data.currency), data.currency
        # Store currency-independent amounts as decimal text; convert to the selected account currency when completed.
        value = Decimal(data.amount)
        if not value.is_finite() or value <= 0 or value.as_tuple().exponent < -3:
            raise ValueError("Enter a positive amount with at most three decimal places")
        return int(value * 1000), None
    except (ValueError, InvalidOperation) as exc: raise HTTPException(422, str(exc)) from exc

def pending_tags(data: PendingPaymentIn) -> str:
    ordered = []
    seen = set()
    for raw in data.tags:
        name = raw.strip()
        key = name.casefold()
        if name and key not in seen:
            ordered.append(name)
            seen.add(key)
    return "\n".join(ordered)

@app.get("/api/pending-payments")
def list_pending_payments(
    q: str = "", date_from: date | None = None, date_to: date | None = None,
    min_amount: str | None = None, max_amount: str | None = None,
    sort_by: str = "date", sort_direction: str = "asc", group_by: str = "none",
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Return one filtered page of pending income and expense records."""
    filters = []
    if date_from: filters.append(PendingPayment.due_on >= date_from)
    if date_to: filters.append(PendingPayment.due_on <= date_to)
    currencies = db.scalars(select(PendingPayment.currency).distinct()).all()
    divisor_cases = [(PendingPayment.currency == code, Decimal(10) ** scale(code)) for code in currencies]
    divisor = case(*divisor_cases, else_=Decimal(100)) if divisor_cases else Decimal(100)
    stored = cast(PendingPayment.amount_minor, Numeric) / divisor
    amount = case((PendingPayment.amount_value.is_not(None), cast(PendingPayment.amount_value, Numeric)), else_=stored)
    for raw, is_min in ((min_amount, True), (max_amount, False)):
        if raw not in (None, ""):
            try:
                value = Decimal(raw)
                if not value.is_finite() or value < 0: raise ValueError()
            except (InvalidOperation, ValueError):
                raise HTTPException(422, "Enter a valid amount")
            filters.append(amount >= value if is_min else amount <= value)
    if min_amount not in (None, "") and max_amount not in (None, "") and Decimal(min_amount) > Decimal(max_amount):
        raise HTTPException(422, "Minimum amount cannot exceed maximum amount")
    needle = q.strip()
    if needle:
        uid_type, separator, uid_value = needle.upper().partition("-")
        uid_query = bool(separator and uid_type in {"INC", "EXP"} and uid_value.isdigit())
        if uid_query:
            filters.extend((or_(PendingPayment.id == int(uid_value), PendingPayment.completed_transaction_id == int(uid_value)),
                PendingPayment.kind == ("income" if uid_type == "INC" else "expense")))
        elif needle.upper() in {"INC", "EXP"}:
            filters.append(PendingPayment.kind == ("income" if needle.upper() == "INC" else "expense"))
        elif needle.lower() in {"completed", "done"}:
            filters.append(PendingPayment.completed_transaction_id.is_not(None))
        elif needle.lower() in {"pending", "not completed"}:
            filters.append(PendingPayment.completed_transaction_id.is_(None))
        else:
            like = f"%{needle}%"
            filters.append(or_(
                cast(PendingPayment.id, String).ilike(like), PendingPayment.kind.ilike(like),
                PendingPayment.description.ilike(like), cast(PendingPayment.due_on, String).ilike(like),
                PendingPayment.due_time.ilike(like), PendingPayment.currency.ilike(like),
                cast(amount, String).ilike(like), cast(PendingPayment.completed_transaction_id, String).ilike(like),
                PendingPayment.tags_text.ilike(like), Account.name.ilike(like),
                PendingPayment.category.has(or_(Category.name.ilike(like), Category.parent.has(Category.name.ilike(like)))),
            ))
    safe_sort = sort_by if sort_by in {"date","id","type","description","amount","category","status"} else "date"
    safe_group = group_by if group_by in {"none","type","month","category","status"} else "none"
    desc = sort_direction.lower() == "desc"
    category_parent = aliased(Category)
    category_label = select(
        func.lower(case(
            (category_parent.name.is_not(None), func.concat(category_parent.name, " > ", Category.name)),
            else_=Category.name,
        ))
    ).select_from(Category).outerjoin(category_parent, Category.parent_id == category_parent.id).where(Category.id == PendingPayment.category_id).scalar_subquery()
    sort_col = {
        "date": (PendingPayment.due_on, PendingPayment.due_time),
        "id": (PendingPayment.id,), "type": (PendingPayment.kind,),
        "description": (func.lower(func.coalesce(PendingPayment.description, PendingPayment.kind)),),
        "amount": (amount,),
        "category": (func.coalesce(category_label, ""),),
        "status": (PendingPayment.completed_transaction_id.is_not(None),),
    }[safe_sort]
    ordering = [col.desc() if desc else col.asc() for col in sort_col]
    pending_group_sort = {
        "type": func.lower(PendingPayment.kind),
        "month": func.to_char(PendingPayment.due_on, "YYYY-MM"),
        "category": func.coalesce(category_label, "uncategorized"),
        "status": PendingPayment.completed_transaction_id.is_not(None),
    }
    group_ordering = [pending_group_sort[safe_group].asc()] if safe_group != "none" else []
    total = int(db.scalar(select(func.count(PendingPayment.id)).select_from(PendingPayment)
        .outerjoin(Account, PendingPayment.account_id == Account.id).where(*filters)) or 0)
    rows = db.execute(select(PendingPayment, Account.name).outerjoin(Account, PendingPayment.account_id == Account.id)
        .options(joinedload(PendingPayment.category).joinedload(Category.parent)).where(*filters)
        .order_by(PendingPayment.completed_transaction_id.is_not(None).asc(), *group_ordering, *ordering,
            PendingPayment.due_on.asc(), PendingPayment.due_time.asc(), PendingPayment.id.asc())
        .offset((page - 1) * page_size).limit(page_size)).all()
    result = []
    for item, account_name in rows:
        row = pending_out(item); row["account_name"] = account_name; result.append(row)
    return {"items": result, "total": total, "page": page, "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size}

@app.post("/api/pending-payments", status_code=201)
def create_pending_payment(data: PendingPaymentIn, db: Session = Depends(get_db)):
    amount, currency = validate_pending(db, data)
    selected_account = db.get(Account, data.account_id) if data.account_id else None
    if selected_account and currency is None:
        amount, currency = to_minor(data.amount, selected_account.currency), selected_account.currency
    get_or_create_tags(db, data.tags)
    item = PendingPayment(amount_minor=amount if currency else 0, currency=currency or "LKR", amount_value=None if currency else data.amount,
                          account_id=data.account_id, kind=data.kind, due_on=data.due_on, due_time=data.due_time,
                          description=data.description.strip(), category_id=data.category_id, tags_text=pending_tags(data))
    db.add(item); db.commit(); db.refresh(item); return pending_out(item, db)

@app.put("/api/pending-payments/{pending_id}")
def update_pending_payment(pending_id: int, data: PendingPaymentIn, db: Session = Depends(get_db)):
    item = db.get(PendingPayment, pending_id)
    if not item: raise HTTPException(404, "Pending expense/income not found")
    amount, currency = validate_pending(db, data)
    linked = db.get(Transaction, item.completed_transaction_id) if item.completed_transaction_id else None
    if linked:
        raise HTTPException(400, "Undo this completed record before editing it")
    selected_account = db.get(Account, data.account_id) if data.account_id else None
    if selected_account and currency is None:
        amount, currency = to_minor(data.amount, selected_account.currency), selected_account.currency
    get_or_create_tags(db, data.tags)
    item.amount_minor=amount if currency else 0; item.currency=currency or "LKR"; item.amount_value=None if currency else data.amount; item.account_id=data.account_id; item.kind=data.kind
    item.due_on=data.due_on; item.due_time=data.due_time; item.description=data.description.strip(); item.category_id=data.category_id; item.tags_text=pending_tags(data)
    db.commit(); db.refresh(item); return pending_out(item, db)


@app.delete("/api/pending-payments/{pending_id}", status_code=204)
def delete_pending_payment(pending_id: int, db: Session = Depends(get_db)):
    item = db.get(PendingPayment, pending_id)
    if not item: raise HTTPException(404, "Pending expense/income not found")
    # Removing a pending row must not remove the real transaction it produced.
    db.delete(item); db.commit(); return Response(status_code=204)

@app.post("/api/pending-payments/{pending_id}/done")
def complete_pending_payment(pending_id: int, data: PendingCompleteIn, db: Session = Depends(get_db)):
    item = db.get(PendingPayment, pending_id)
    if not item: raise HTTPException(404, "Pending expense/income not found")
    if item.completed_transaction_id and db.get(Transaction, item.completed_transaction_id):
        raise HTTPException(409, "This pending payment is already marked done")
    selected_account_id = item.account_id if item.account_id is not None else data.account_id
    account = db.get(Account, selected_account_id) if selected_account_id is not None else None
    if not account: raise HTTPException(400, "Choose an eligible account in the pending transaction form before marking it done")
    if account.account_type.lower() == "investment": raise HTTPException(400, "Investment accounts cannot be used for pending transactions")
    if item.amount_value is None and account.currency != item.currency:
        raise HTTPException(400, f"The pending amount is in {item.currency}; edit the pending record and choose an account using that currency")
    tx_currency = item.currency if item.amount_value is None else account.currency
    try: tx_amount = item.amount_minor if item.amount_value is None else to_minor(item.amount_value, account.currency)
    except ValueError as exc: raise HTTPException(422, str(exc)) from exc
    tags = [x for x in (item.tags_text or "").split("\n") if x]
    completed_at = app_now()
    tx = Transaction(kind=item.kind or "expense", amount_minor=tx_amount, currency=tx_currency, occurred_on=completed_at.date(),
                     occurred_time=completed_at.strftime("%H:%M"), description=item.description, account_id=account.id,
                     category_id=item.category_id, tags=get_or_create_tags(db, tags))
    tx.source_pending_id = item.id
    item.account_id = account.id
    db.add(tx); db.flush(); save_transaction_tag_order(db, tx); item.completed_transaction_id = tx.id; db.commit(); db.refresh(item)
    return pending_out(item, db)

@app.post("/api/pending-payments/{pending_id}/undo")
def undo_pending_payment(pending_id: int, db: Session = Depends(get_db)):
    item = db.get(PendingPayment, pending_id)
    if not item: raise HTTPException(404, "Pending expense/income not found")
    linked = db.get(Transaction, item.completed_transaction_id) if item.completed_transaction_id else None
    if linked: db.delete(linked)
    item.completed_transaction_id = None
    db.commit(); db.refresh(item); return pending_out(item, db)

@app.post("/api/transactions", status_code=201)
def create_transaction(data: TransactionIn, db: Session = Depends(get_db)):
    amount = validate_transaction(db, data)
    t = Transaction(kind=data.kind, amount_minor=amount, currency=data.currency, occurred_on=data.occurred_on, occurred_time=data.occurred_time, description=data.description.strip(), location=data.location.strip(), payment_type_id=data.payment_type_id, account_id=data.account_id, category_id=data.category_id, tags=get_or_create_tags(db, data.tags))
    db.add(t); db.flush(); save_transaction_tag_order(db, t); db.commit(); db.refresh(t); return transaction_out(t)

@app.put("/api/transactions/{transaction_id}")
def update_transaction(transaction_id: int, data: TransactionIn, db: Session = Depends(get_db)):
    t = db.get(Transaction, transaction_id)
    if not t: raise HTTPException(404, "Transaction not found")
    amount = validate_transaction(db, data)
    t.kind=data.kind; t.amount_minor=amount; t.currency=data.currency; t.occurred_on=data.occurred_on; t.occurred_time=data.occurred_time; t.description=data.description.strip(); t.location=data.location.strip(); t.payment_type_id=data.payment_type_id; t.account_id=data.account_id; t.category_id=data.category_id; t.tags=get_or_create_tags(db, data.tags)
    save_transaction_tag_order(db, t); db.commit(); db.refresh(t); return transaction_out(t)

@app.delete("/api/transactions/{transaction_id}", status_code=204)
def delete_transaction(transaction_id: int, db: Session = Depends(get_db)):
    t = db.get(Transaction, transaction_id)
    if not t: raise HTTPException(404, "Transaction not found")
    # A completed pending row is lifecycle-linked to this transaction. Deleting
    # the transaction removes that pending row as well, rather than reopening it.
    db.execute(PendingPayment.__table__.delete().where(PendingPayment.completed_transaction_id == transaction_id))
    db.delete(t); db.commit(); return Response(status_code=204)

@app.get("/api/transfers")
def list_transfers(db: Session = Depends(get_db)):
    rows = db.scalars(select(Transfer).order_by(Transfer.occurred_on.desc(), Transfer.id.desc())).all()
    return [{"id": t.id, "source_account_id": t.source_account_id, "destination_account_id": t.destination_account_id, "source_amount": from_minor(t.source_amount_minor,t.source_currency), "destination_amount": from_minor(t.destination_amount_minor,t.destination_currency), "source_currency": t.source_currency, "destination_currency": t.destination_currency, "occurred_on": t.occurred_on.isoformat(), "occurred_time": t.occurred_time, "description": t.description} for t in rows]

@app.post("/api/transfers", status_code=201)
def create_transfer(data: TransferIn, db: Session = Depends(get_db)):
    source = db.get(Account, data.source_account_id); dest = db.get(Account, data.destination_account_id)
    if not source or not dest: raise HTTPException(404, "Source or destination account not found")
    try:
        source_minor = to_minor(data.source_amount, source.currency)
        if data.destination_amount is None:
            if source.currency != dest.currency: raise HTTPException(422, "Destination amount is required for cross-currency transfers")
            dest_minor = source_minor
        else: dest_minor = to_minor(data.destination_amount, dest.currency)
    except ValueError as exc: raise HTTPException(422, str(exc)) from exc
    t = Transfer(source_account_id=source.id, destination_account_id=dest.id, source_amount_minor=source_minor, destination_amount_minor=dest_minor, source_currency=source.currency, destination_currency=dest.currency, occurred_on=data.occurred_on, occurred_time=data.occurred_time, description=data.description.strip(), tags_text="\n".join(x.name for x in get_or_create_tags(db, data.tags)))
    db.add(t); db.commit(); db.refresh(t)
    return {"id": t.id, "source_account_id": t.source_account_id, "destination_account_id": t.destination_account_id, "source_amount": from_minor(t.source_amount_minor,t.source_currency), "destination_amount": from_minor(t.destination_amount_minor,t.destination_currency), "source_currency": t.source_currency, "destination_currency": t.destination_currency, "occurred_on": t.occurred_on.isoformat(), "occurred_time": t.occurred_time, "description": t.description, "tags": [x for x in (t.tags_text or "").split("\n") if x]}

@app.put("/api/transfers/{transfer_id}")
def update_transfer(transfer_id: int, data: TransferIn, db: Session = Depends(get_db)):
    t = db.get(Transfer, transfer_id)
    if not t: raise HTTPException(404, "Transfer not found")
    source, dest = db.get(Account, data.source_account_id), db.get(Account, data.destination_account_id)
    if not source or not dest: raise HTTPException(404, "Source or destination account not found")
    try:
        source_minor = to_minor(data.source_amount, source.currency)
        if data.destination_amount is None:
            if source.currency != dest.currency: raise HTTPException(422, "Destination amount is required for cross-currency transfers")
            dest_minor = source_minor
        else: dest_minor = to_minor(data.destination_amount, dest.currency)
    except ValueError as exc: raise HTTPException(422, str(exc)) from exc
    t.source_account_id=source.id; t.destination_account_id=dest.id; t.source_amount_minor=source_minor; t.destination_amount_minor=dest_minor; t.source_currency=source.currency; t.destination_currency=dest.currency; t.occurred_on=data.occurred_on; t.occurred_time=data.occurred_time; t.description=data.description.strip(); t.tags_text="\n".join(x.name for x in get_or_create_tags(db, data.tags))
    db.commit(); db.refresh(t)
    return {"id":t.id,"source_account_id":t.source_account_id,"destination_account_id":t.destination_account_id,"source_amount":from_minor(t.source_amount_minor,t.source_currency),"destination_amount":from_minor(t.destination_amount_minor,t.destination_currency),"source_currency":t.source_currency,"destination_currency":t.destination_currency,"occurred_on":t.occurred_on.isoformat(),"occurred_time":t.occurred_time,"description":t.description,"tags":[x for x in (t.tags_text or "").split("\n") if x]}

@app.delete("/api/transfers/{transfer_id}", status_code=204)
def delete_transfer(transfer_id: int, db: Session = Depends(get_db)):
    t=db.get(Transfer, transfer_id)
    if not t: raise HTTPException(404, "Transfer not found")
    db.delete(t); db.commit(); return Response(status_code=204)

@app.get("/api/records/{record_type}/{record_id}/balances-after")
def balances_after(record_type: str, record_id: int, db: Session = Depends(get_db)):
    if record_type not in ("income", "expense", "transfer"): raise HTTPException(422, "Invalid record type")
    events=[]
    for t in db.scalars(select(Transaction)).all(): events.append((t.occurred_on.isoformat(),t.occurred_time,0,t.id,"income" if t.kind=="income" else "expense",t))
    for t in db.scalars(select(Transfer)).all(): events.append((t.occurred_on.isoformat(),t.occurred_time,1,t.id,"transfer",t))
    events.sort(key=lambda x:(x[0],x[1],x[2],x[3]))
    balances={a.id:a.opening_balance_minor for a in db.scalars(select(Account)).all()}
    target_found=False
    for day,tm,_,eid,kind,item in events:
        if kind=="income": balances[item.account_id]=balances.get(item.account_id,0)+item.amount_minor
        elif kind=="expense": balances[item.account_id]=balances.get(item.account_id,0)-item.amount_minor
        else:
            balances[item.source_account_id]=balances.get(item.source_account_id,0)-item.source_amount_minor
            balances[item.destination_account_id]=balances.get(item.destination_account_id,0)+item.destination_amount_minor
        if kind==record_type and eid==record_id: target_found=True; break
    if not target_found: raise HTTPException(404,"Record not found")
    return [{"account_id":a.id,"account_name":a.name,"currency":a.currency,"balance":from_minor(balances.get(a.id,0),a.currency)} for a in db.scalars(select(Account).order_by(Account.name)).all()]

@app.post("/api/exchange-rates", status_code=201)
def save_rate(data: ExchangeRateIn, db: Session = Depends(get_db)):
    base, quote = data.base_currency.upper(), data.quote_currency.upper()
    try: rate = Decimal(data.rate)
    except InvalidOperation: raise HTTPException(422, "Invalid exchange rate")
    if base == quote or not rate.is_finite() or rate <= 0: raise HTTPException(422, "Rate must be positive and currencies must differ")
    item = db.scalar(select(ExchangeRate).where(ExchangeRate.base_currency==base, ExchangeRate.quote_currency==quote, ExchangeRate.rate_date==data.rate_date))
    if item: item.rate=str(rate)
    else: db.add(ExchangeRate(base_currency=base, quote_currency=quote, rate_date=data.rate_date, rate=str(rate)))
    db.commit(); return {"base_currency": base, "quote_currency": quote, "rate_date": data.rate_date.isoformat(), "rate": str(rate)}

@app.get("/api/exchange-rates")
def list_rates(db: Session = Depends(get_db)):
    return [{"base_currency": r.base_currency, "quote_currency": r.quote_currency, "rate_date": r.rate_date.isoformat(), "rate": r.rate} for r in db.scalars(select(ExchangeRate).order_by(ExchangeRate.rate_date.desc())).all()]

@app.get("/api/reports/chart-transactions")
def report_chart_transactions(db: Session = Depends(get_db)):
    """Return complete chart history with eager-loaded relations and batched transfer metadata."""
    transaction_rows = db.scalars(
        select(Transaction)
        .options(
            joinedload(Transaction.account),
            joinedload(Transaction.category).joinedload(Category.parent),
            selectinload(Transaction.tags),
        )
        .order_by(Transaction.occurred_on, Transaction.occurred_time, Transaction.id)
    ).unique().all()
    result = [transaction_out(item) for item in transaction_rows]

    source_account = aliased(Account)
    destination_account = aliased(Account)
    transfer_rows = db.execute(
        select(Transfer, source_account.name, destination_account.name)
        .join(source_account, Transfer.source_account_id == source_account.id)
        .join(destination_account, Transfer.destination_account_id == destination_account.id)
        .order_by(Transfer.occurred_on, Transfer.occurred_time, Transfer.id)
    ).all()
    tag_names = {
        name.strip()
        for transfer, _, _ in transfer_rows
        for name in (transfer.tags_text or "").split("\n")
        if name.strip()
    }
    tag_colors = {}
    if tag_names:
        tag_colors = {
            item.name.casefold(): item.bg_color
            for item in db.scalars(select(Tag).where(func.lower(Tag.name).in_([name.casefold() for name in tag_names]))).all()
        }

    for transfer, source_name, destination_name in transfer_rows:
        names = [name for name in (transfer.tags_text or "").split("\n") if name]
        result.append({
            "id": transfer.id, "record_type": "transfer", "kind": "transfer",
            "amount": from_minor(transfer.source_amount_minor, transfer.source_currency),
            "currency": transfer.source_currency, "occurred_on": transfer.occurred_on.isoformat(),
            "occurred_time": transfer.occurred_time, "description": transfer.description,
            "account_id": transfer.source_account_id, "account_name": source_name,
            "category_id": None, "category_name": "Transfer", "category_font_color": "#64748b",
            "tags": names, "tag_colors": {name: tag_colors[name.casefold()] for name in names if name.casefold() in tag_colors},
            "source_account_id": transfer.source_account_id,
            "destination_account_id": transfer.destination_account_id,
            "source_amount": from_minor(transfer.source_amount_minor, transfer.source_currency),
            "destination_amount": from_minor(transfer.destination_amount_minor, transfer.destination_currency),
            "source_currency": transfer.source_currency,
            "destination_currency": transfer.destination_currency,
            "destination_account_name": destination_name,
        })
    result.sort(key=lambda row: (row["occurred_on"], row.get("occurred_time", "12:00"), row["id"]))
    return result

@app.get("/api/reports/chart-pending-payments")
def report_chart_pending_payments(db: Session = Depends(get_db)):
    """Return complete pending history for chart calculations, independently of list pagination."""
    rows = db.execute(
        select(PendingPayment, Account.name)
        .outerjoin(Account, PendingPayment.account_id == Account.id)
        .options(joinedload(PendingPayment.category).joinedload(Category.parent))
        .order_by(PendingPayment.due_on, PendingPayment.due_time, PendingPayment.id)
    ).all()
    result = []
    for item, account_name in rows:
        row = pending_out(item)
        row["account_name"] = account_name
        result.append(row)
    return result

@app.get("/api/reports/summary")
def report_summary(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db)):
    filters = []
    if date_from:
        filters.append(Transaction.occurred_on >= date_from)
    if date_to:
        filters.append(Transaction.occurred_on <= date_to)

    totals_rows = db.execute(
        select(Transaction.currency, Transaction.kind, func.coalesce(func.sum(Transaction.amount_minor), 0))
        .where(*filters)
        .group_by(Transaction.currency, Transaction.kind)
    ).all()
    totals = {}
    for currency, kind, amount in totals_rows:
        totals.setdefault(currency, {"currency": currency, "income_minor": 0, "expense_minor": 0})
        totals[currency][f"{kind}_minor"] = int(amount or 0)

    by_currency = []
    for currency, item in totals.items():
        income_minor = item["income_minor"]
        expense_minor = item["expense_minor"]
        by_currency.append({
            "currency": currency,
            "income": from_minor(income_minor, currency),
            "expense": from_minor(expense_minor, currency),
            "net": from_minor(income_minor - expense_minor, currency),
        })

    parent = aliased(Category)
    category_rows = db.execute(
        select(Category.id, Category.name, parent.name, Transaction.currency,
               func.coalesce(func.sum(Transaction.amount_minor), 0))
        .select_from(Transaction)
        .outerjoin(Category, Transaction.category_id == Category.id)
        .outerjoin(parent, Category.parent_id == parent.id)
        .where(Transaction.kind == "expense", *filters)
        .group_by(Category.id, Category.name, parent.name, Transaction.currency)
    ).all()
    expenses_by_category = []
    for category_id, category_name, parent_name, currency, amount in category_rows:
        label = (f"{parent_name} > {category_name}" if parent_name else category_name) if category_id else "Uncategorized"
        expenses_by_category.append({
            "category": label, "currency": currency,
            "amount": from_minor(int(amount or 0), currency),
        })
    expenses_by_category.sort(key=lambda item: (item["category"], item["currency"]))
    first_income_date = db.scalar(select(func.min(Transaction.occurred_on)).where(Transaction.kind == "income"))
    first_expense_date = db.scalar(select(func.min(Transaction.occurred_on)).where(Transaction.kind == "expense"))
    return {
        "by_currency": sorted(by_currency, key=lambda item: item["currency"]),
        "expenses_by_category": expenses_by_category,
        "first_income_date": first_income_date.isoformat() if first_income_date else "",
        "first_expense_date": first_expense_date.isoformat() if first_expense_date else "",
        "note": "Amounts are grouped by currency and are not added across currencies.",
    }

@app.get("/api/export/transactions.csv")
def export_csv(db: Session = Depends(get_db)):
    """Export every transaction/transfer field shown in the records list."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "record_id", "date", "time", "type", "amount", "currency",
        "description", "location", "payment_type_id", "account", "destination_account", "destination_currency",
        "destination_amount", "category", "subcategory", "tags",
    ])
    transactions = db.scalars(select(Transaction).order_by(
        Transaction.occurred_on, Transaction.occurred_time, Transaction.id
    )).all()
    for t in transactions:
        category = t.category
        parent_name = category.parent.name if category and category.parent_id and category.parent else ""
        category_name = category.name if category else ""
        writer.writerow([
            f"{t.kind[:3].upper()}-{t.id:06d}", t.occurred_on.isoformat(),
            t.occurred_time or "", t.kind, from_minor(t.amount_minor, t.currency), t.currency,
            t.description or "", t.location or "", t.payment_type_id or "", t.account.name if t.account else "", "", "", "",
            parent_name or category_name, category_name if parent_name else "",
            ", ".join(tag.name for tag in t.tags),
        ])
    transfers = db.scalars(select(Transfer).order_by(
        Transfer.occurred_on, Transfer.occurred_time, Transfer.id
    )).all()
    for t in transfers:
        source = db.get(Account, t.source_account_id)
        destination = db.get(Account, t.destination_account_id)
        writer.writerow([
            f"TRF-{t.id:06d}", t.occurred_on.isoformat(), t.occurred_time or "", "transfer",
            from_minor(t.source_amount_minor, t.source_currency), t.source_currency,
            t.description or "", "", "", source.name if source else "", destination.name if destination else "",
            t.destination_currency, from_minor(t.destination_amount_minor, t.destination_currency), "", "",
            ", ".join(tag for tag in (t.tags_text or "").split("\n") if tag),
        ])
    return Response(output.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=transactions.csv"})

@app.get("/api/settings/storage")
def storage_info():
    return {"database": "Supabase PostgreSQL", "local_only": False, "persistence": "server_database"}

@app.post("/api/dev/seed")
def seed_demo(db: Session = Depends(get_db)):
    """Optional demo data; safe to call repeatedly."""
    if db.scalar(select(Account.id).limit(1)): return {"message": "Database already has accounts; no demo data inserted."}
    cash=Account(name="Cash",currency="LKR",account_type="cash",opening_balance_minor=2500000)
    bank=Account(name="Savings",currency="LKR",account_type="bank",opening_balance_minor=10000000)
    usd=Account(name="USD Wallet",currency="USD",account_type="wallet",opening_balance_minor=25000)
    food=Category(name="Groceries",kind="expense"); salary=Category(name="Salary",kind="income"); tag=Tag(name="essential")
    db.add_all([cash,bank,usd,food,salary,tag]); db.flush()
    db.add_all([Transaction(kind="expense",amount_minor=850000,currency="LKR",occurred_on=date.today(),description="Weekly groceries",account_id=cash.id,category_id=food.id,tags=[tag]),Transaction(kind="income",amount_minor=25000000,currency="LKR",occurred_on=date.today(),description="Monthly salary",account_id=bank.id,category_id=salary.id)])
    db.commit(); return {"message": "Demo data inserted."}


# Mount the built React frontend after API routes. In development Vite serves the UI;
# in the packaged desktop build FastAPI serves the compiled UI from the same origin.
try:
    from fastapi.staticfiles import StaticFiles
    _bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    _frontend_dist = _bundle_root / "frontend" / "dist"
    if _frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=str(_frontend_dist), html=True), name="frontend")
except Exception:
    # Keep the API usable in development even when the frontend has not been built yet.
    pass