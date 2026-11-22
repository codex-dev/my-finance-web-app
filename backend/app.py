from __future__ import annotations

import asyncio
import csv
import io
import os
import json
import sqlite3
import base64
import hashlib
import secrets
import sys
from threading import RLock
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Response, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import (Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, update,
                        create_engine, func, or_, select)
from sqlalchemy import inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker
from sqlalchemy.pool import StaticPool
from cryptography.fernet import Fernet, InvalidToken

DATA_DIR = Path(os.environ.get("FINANCE_DATA_DIR", Path.home() / ".local-finance-app"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "finance.db"  # Encrypted Fernet payload while locked/stopped.
AUTH_PATH = DATA_DIR / "security.json"  # Salt only; never contains the password.
DB_MAGIC = b"MYFINANCE-ENC1\n"
BACKUP_MAGIC = b"MYFINANCE-BACKUP1\n"
_engine_lock = RLock()
# The in-memory SQLite database uses StaticPool (one shared connection). Serialize
# API requests so concurrent reads/writes and encrypted snapshots cannot race.
_api_request_lock = asyncio.Lock()
_is_unlocked = False
_crypto_key: bytes | None = None

def _new_memory_engine():
    return create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

engine = _new_memory_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

def _derive_key(password: str, salt: bytes) -> bytes:
    raw = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000, dklen=32)
    return base64.urlsafe_b64encode(raw)

def _serialize_database() -> bytes:
    with engine.connect() as conn:
        raw = conn.connection.driver_connection
        return raw.serialize()

def _replace_database(data: bytes | None = None):
    global engine, SessionLocal
    with _engine_lock:
        try: engine.dispose()
        except Exception: pass
        engine = _new_memory_engine()
        if data:
            with engine.connect() as conn:
                conn.connection.driver_connection.deserialize(data)
        Base.metadata.create_all(engine)
        SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        _migrate_database()

def _migrate_database():
    for table_name, column_name, declaration in (("categories", "font_color", "VARCHAR(7) NOT NULL DEFAULT '#334155'"), ("tags", "bg_color", "VARCHAR(7) NOT NULL DEFAULT '#e8eefc'")):
        columns = {column["name"] for column in inspect(engine).get_columns(table_name)}
        if column_name not in columns:
            with engine.begin() as connection: connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {declaration}"))
    account_columns = {column["name"] for column in inspect(engine).get_columns("accounts")}
    if "sort_order" not in account_columns:
        with engine.begin() as connection: connection.execute(text("ALTER TABLE accounts ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0"))
    transaction_columns = {column["name"] for column in inspect(engine).get_columns("transactions")}
    if "location" not in transaction_columns:
        with engine.begin() as connection: connection.execute(text("ALTER TABLE transactions ADD COLUMN location VARCHAR(250) NOT NULL DEFAULT ''"))
    if "payment_type_id" not in transaction_columns:
        with engine.begin() as connection: connection.execute(text("ALTER TABLE transactions ADD COLUMN payment_type_id INTEGER"))
    pending_columns = {column["name"] for column in inspect(engine).get_columns("pending_payments")}
    if "kind" not in pending_columns:
        with engine.begin() as connection: connection.execute(text("ALTER TABLE pending_payments ADD COLUMN kind VARCHAR(10) NOT NULL DEFAULT 'expense'"))
    if "amount_value" not in pending_columns:
        with engine.begin() as connection: connection.execute(text("ALTER TABLE pending_payments ADD COLUMN amount_value TEXT"))
    if "account_id" not in pending_columns:
        with engine.begin() as connection: connection.execute(text("ALTER TABLE pending_payments ADD COLUMN account_id INTEGER"))
    transaction_columns = {column["name"] for column in inspect(engine).get_columns("transactions")}
    if "source_pending_id" not in transaction_columns:
        with engine.begin() as connection: connection.execute(text("ALTER TABLE transactions ADD COLUMN source_pending_id INTEGER"))
    tag_link_columns = {column["name"] for column in inspect(engine).get_columns("transaction_tags")}
    if "position" not in tag_link_columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE transaction_tags ADD COLUMN position INTEGER NOT NULL DEFAULT 0"))
            # Existing order was not persisted historically; use stable tag id order for legacy records.
            connection.execute(text("UPDATE transaction_tags SET position = tag_id"))
    for table_name in ("transactions", "transfers"):
        columns = {column["name"] for column in inspect(engine).get_columns(table_name)}
        if "occurred_time" not in columns:
            with engine.begin() as connection: connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN occurred_time VARCHAR(5) NOT NULL DEFAULT '12:00'"))
        if table_name == "transfers" and "tags_text" not in columns:
            with engine.begin() as connection: connection.execute(text("ALTER TABLE transfers ADD COLUMN tags_text TEXT NOT NULL DEFAULT ''"))

def _persist_encrypted():
    if not _is_unlocked or not _crypto_key: return
    payload = Fernet(_crypto_key).encrypt(_serialize_database())
    temp = DB_PATH.with_suffix(".tmp")
    temp.write_bytes(DB_MAGIC + payload)
    temp.replace(DB_PATH)

def _load_legacy_database() -> bytes | None:
    if not DB_PATH.exists(): return None
    raw = DB_PATH.read_bytes()
    if raw.startswith(DB_MAGIC): return None
    if raw.startswith(b"SQLite format 3\x00"): return raw
    raise ValueError("The finance database format is not recognized. Restore a valid backup before continuing.")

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
    merchant: Mapped[str] = mapped_column(String(120), default="")
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"), nullable=True)
    # Keep provenance even if the corresponding pending row is later deleted.
    source_pending_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    tags: Mapped[list[Tag]] = relationship(secondary="transaction_tags", order_by="TransactionTag.position")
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
    completed_transaction_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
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

Base.metadata.create_all(engine)
_migrate_database()

app = FastAPI(title="My Finance API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"], allow_credentials=False, allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["*"])

class PasswordIn(BaseModel):
    password: str = Field(min_length=10, max_length=256)

class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=10, max_length=256)

class ImportDatabaseIn(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    data_base64: str = Field(min_length=1)
    # Omitted when first attempting a silent import with the currently unlocked key.
    password: str | None = Field(default=None, min_length=1, max_length=256)

@app.get("/api/auth/status")
def auth_status():
    configured = AUTH_PATH.exists()
    return {"configured": configured, "unlocked": _is_unlocked, "legacy_data": bool(DB_PATH.exists() and not DB_PATH.read_bytes().startswith(DB_MAGIC)) if DB_PATH.exists() else False}

@app.post("/api/auth/setup")
def auth_setup(data: PasswordIn):
    global _is_unlocked, _crypto_key
    if AUTH_PATH.exists(): raise HTTPException(409, "A password is already configured. Unlock the app instead.")
    if len(data.password) < 10: raise HTTPException(422, "Use at least 10 characters for your password.")
    if DB_PATH.exists() and DB_PATH.read_bytes().startswith(DB_MAGIC):
        raise HTTPException(500, "An encrypted database exists but its password metadata is missing. Do not reset or delete these files; restore security.json from the same backup set.")
    try: legacy = _load_legacy_database()
    except ValueError as exc: raise HTTPException(400, str(exc))
    salt = secrets.token_bytes(16)
    key = _derive_key(data.password, salt)
    if legacy:
        _replace_database(legacy)
    else:
        _replace_database()
    AUTH_PATH.write_text(json.dumps({"salt": base64.b64encode(salt).decode("ascii"), "kdf": "PBKDF2-HMAC-SHA256-600000", "format": 1}), encoding="utf-8")
    _crypto_key = key
    _is_unlocked = True
    _persist_encrypted()
    # Remove the legacy plaintext SQLite database only after encrypted replacement is safely written.
    return {"unlocked": True, "message": "Password configured and database encrypted."}

@app.post("/api/auth/unlock")
def auth_unlock(data: PasswordIn):
    global _is_unlocked, _crypto_key
    if not AUTH_PATH.exists(): raise HTTPException(409, "Set up a password first.")
    config = json.loads(AUTH_PATH.read_text(encoding="utf-8"))
    key = _derive_key(data.password, base64.b64decode(config["salt"]))
    if not DB_PATH.exists(): raise HTTPException(500, "Encrypted database is missing. Restore a backup.")
    raw = DB_PATH.read_bytes()
    try:
        if not raw.startswith(DB_MAGIC): raise InvalidToken
        plain = Fernet(key).decrypt(raw[len(DB_MAGIC):])
    except InvalidToken: raise HTTPException(401, "Incorrect password or encrypted database is damaged.")
    _replace_database(plain)
    _crypto_key = key
    _is_unlocked = True
    return {"unlocked": True}

@app.post("/api/auth/lock")
def auth_lock():
    global _is_unlocked, _crypto_key
    if _is_unlocked: _persist_encrypted()
    _is_unlocked = False
    _crypto_key = None
    _replace_database()
    return {"locked": True}

@app.post("/api/auth/change-password")
def auth_change_password(data: ChangePasswordIn):
    global _crypto_key
    if not _is_unlocked or not _crypto_key: raise HTTPException(423, "Unlock the app first.")
    try: current = Fernet(_crypto_key).decrypt(DB_PATH.read_bytes()[len(DB_MAGIC):])
    except Exception: current = _serialize_database()
    config = json.loads(AUTH_PATH.read_text(encoding="utf-8"))
    old_key = _derive_key(data.current_password, base64.b64decode(config["salt"]))
    try: Fernet(old_key).decrypt(DB_PATH.read_bytes()[len(DB_MAGIC):])
    except Exception: raise HTTPException(401, "Current password is incorrect.")
    salt = secrets.token_bytes(16)
    new_key = _derive_key(data.new_password, salt)
    AUTH_PATH.write_text(json.dumps({"salt": base64.b64encode(salt).decode("ascii"), "kdf": "PBKDF2-HMAC-SHA256-600000", "format": 1}), encoding="utf-8")
    _crypto_key = new_key
    payload = DB_MAGIC + Fernet(new_key).encrypt(current)
    temp = DB_PATH.with_suffix(".tmp"); temp.write_bytes(payload); temp.replace(DB_PATH)
    return {"changed": True}

@app.middleware("http")
async def require_unlock_and_encrypt_writes(request: Request, call_next):
    path = request.url.path
    if not path.startswith("/api/"):
        return await call_next(request)
    # StaticPool shares one sqlite connection across worker threads. Keep each
    # request (including the encrypted snapshot after writes) in one critical section.
    async with _api_request_lock:
        open_paths = {"/api/auth/status", "/api/auth/setup", "/api/auth/unlock", "/api/auth/lock", "/api/auth/change-password", "/api/health", "/docs", "/openapi.json", "/redoc"}
        if path not in open_paths and not _is_unlocked and get_db not in app.dependency_overrides:
            return Response(content=json.dumps({"detail": "App is locked. Enter your password to continue."}), status_code=423, media_type="application/json")
        response = await call_next(request)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and path not in open_paths and response.status_code < 400 and _is_unlocked:
            _persist_encrypted()
        return response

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
    return {"id": a.id, "name": a.name, "currency": a.currency, "account_type": a.account_type, "sort_order": a.sort_order, "opening_balance": from_minor(a.opening_balance_minor, a.currency), "balance": from_minor(bal, a.currency)}

def transaction_out(t: Transaction):
    return {"id": t.id, "kind": t.kind, "amount": from_minor(t.amount_minor, t.currency), "currency": t.currency, "occurred_on": t.occurred_on.isoformat(), "occurred_time": t.occurred_time, "description": t.description, "location": t.location or "", "payment_type_id": t.payment_type_id, "account_id": t.account_id, "account_name": t.account.name, "category_id": t.category_id, "category_name": (f"{t.category.parent.name} > {t.category.name}" if t.category.parent_id and t.category.parent else t.category.name) if t.category else "", "tags": [x.name for x in t.tags], "tag_colors": {x.name: x.bg_color for x in t.tags}, "category_font_color": t.category.font_color if t.category else "#334155"}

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

@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    # Include a real database round-trip; a live HTTP server alone is not enough
    # to establish that the in-memory database connection is usable.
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
def accounts(db: Session = Depends(get_db)): return [account_out(a, db) for a in db.scalars(select(Account).order_by(Account.sort_order, Account.name)).all()]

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
    items = db.scalars(select(Category).order_by(Category.name)).all()
    return [category_out(c, db) for c in items]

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
    result = []
    transfers = db.scalars(select(Transfer)).all()
    pending_rows = db.scalars(select(PendingPayment)).all()
    for t in db.scalars(select(Tag).order_by(Tag.name)).all():
        transaction_count = db.scalar(select(func.count()).select_from(TransactionTag).where(TransactionTag.tag_id == t.id)) or 0
        transfer_count = sum(1 for transfer in transfers if any(name.casefold() == t.name.casefold() for name in (transfer.tags_text or "").split("\n")))
        pending_count = sum(1 for pending in pending_rows if any(name.casefold() == t.name.casefold() for name in (pending.tags_text or "").split("\n")))
        result.append({"id": t.id, "name": t.name, "bg_color": t.bg_color, "record_count": transaction_count + transfer_count + pending_count})
    return result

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
def list_transactions(q: str = "", kind: str | None = None, account_id: int | None = None, category_id: int | None = None, tag: str | None = None, currency: str | None = None, date_from: date | None = None, date_to: date | None = None, min_amount: str | None = None, max_amount: str | None = None, limit: int = Query(500, ge=1, le=2000), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    stmt = select(Transaction).join(Account).outerjoin(Category).distinct()
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Transaction.description.ilike(like), Account.name.ilike(like), Category.name.ilike(like), Transaction.tags.any(Tag.name.ilike(like))))
    if kind in ("income", "expense"): stmt = stmt.where(Transaction.kind == kind)
    if account_id: stmt = stmt.where(Transaction.account_id == account_id)
    if category_id: stmt = stmt.where(Transaction.category_id == category_id)
    if currency: stmt = stmt.where(Transaction.currency == currency.upper())
    if date_from: stmt = stmt.where(Transaction.occurred_on >= date_from)
    if date_to: stmt = stmt.where(Transaction.occurred_on <= date_to)
    if tag: stmt = stmt.where(Transaction.tags.any(Tag.name.ilike(tag)))
    if min_amount or max_amount:
        if not currency:
            raise HTTPException(422, "Provide currency when filtering by amount")
        if min_amount:
            try: stmt = stmt.where(Transaction.amount_minor >= to_minor(min_amount, currency))
            except ValueError as exc: raise HTTPException(422, str(exc)) from exc
        if max_amount:
            try: stmt = stmt.where(Transaction.amount_minor <= to_minor(max_amount, currency))
            except ValueError as exc: raise HTTPException(422, str(exc)) from exc
    rows = db.scalars(stmt.order_by(Transaction.occurred_on.desc(), Transaction.occurred_time.desc(), Transaction.id.desc())).all()
    result = [transaction_out(t) for t in rows]
    # Only suppress duplication while the source pending record still exists.
    # If the user deletes that pending record, its transaction becomes a normal
    # transaction for duplication purposes, while source_pending_id remains as audit provenance.
    pending_linked_ids = {tx_id for tx_id in db.scalars(select(PendingPayment.completed_transaction_id).where(PendingPayment.completed_transaction_id.is_not(None))).all() if tx_id is not None}
    for row in result:
        row["is_pending_origin"] = row["id"] in pending_linked_ids
    transfers = db.scalars(select(Transfer).order_by(Transfer.occurred_on.desc(), Transfer.occurred_time.desc(), Transfer.id.desc())).all()
    for tr in transfers:
        src, dst = db.get(Account, tr.source_account_id), db.get(Account, tr.destination_account_id)
        tag_names = [x for x in (tr.tags_text or '').split('\n') if x]
        tag_rows = db.scalars(select(Tag).where(Tag.name.in_(tag_names))).all() if tag_names else []
        if q.strip() and not any(q.lower() in value.lower() for value in [tr.description, src.name if src else '', dst.name if dst else '', *tag_names]):
            continue
        if account_id and account_id not in (tr.source_account_id, tr.destination_account_id): continue
        if date_from and tr.occurred_on < date_from: continue
        if date_to and tr.occurred_on > date_to: continue
        result.append({"id": tr.id, "record_type":"transfer", "kind":"transfer", "amount":from_minor(tr.source_amount_minor,tr.source_currency), "currency":tr.source_currency, "occurred_on":tr.occurred_on.isoformat(), "occurred_time":tr.occurred_time, "description":tr.description, "account_id":tr.source_account_id, "account_name":src.name if src else '', "category_id":None, "category_name":"Transfer", "category_font_color":"#64748b", "tags":tag_names, "tag_colors":{x.name:x.bg_color for x in tag_rows}, "source_account_id":tr.source_account_id,"destination_account_id":tr.destination_account_id,"source_amount":from_minor(tr.source_amount_minor,tr.source_currency),"destination_amount":from_minor(tr.destination_amount_minor,tr.destination_currency),"source_currency":tr.source_currency,"destination_currency":tr.destination_currency,"destination_account_name":dst.name if dst else ''})
    result.sort(key=lambda x:(x['occurred_on'],x.get('occurred_time','12:00'),x['id']), reverse=True)
    return result[offset:offset+limit]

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
def list_pending_payments(db: Session = Depends(get_db)):
    return [pending_out(x, db) for x in db.scalars(select(PendingPayment).order_by(PendingPayment.due_on, PendingPayment.due_time, PendingPayment.id)).all()]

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
    completed_at = datetime.now()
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
    """Return all transaction and transfer events for complete chart histories."""
    result = [transaction_out(t) for t in db.scalars(select(Transaction).order_by(Transaction.occurred_on, Transaction.occurred_time, Transaction.id)).all()]
    for tr in db.scalars(select(Transfer).order_by(Transfer.occurred_on, Transfer.occurred_time, Transfer.id)).all():
        src, dst = db.get(Account, tr.source_account_id), db.get(Account, tr.destination_account_id)
        result.append({"id": tr.id, "record_type": "transfer", "kind": "transfer", "amount": from_minor(tr.source_amount_minor, tr.source_currency), "currency": tr.source_currency, "occurred_on": tr.occurred_on.isoformat(), "occurred_time": tr.occurred_time, "description": tr.description, "account_id": tr.source_account_id, "account_name": src.name if src else "", "category_id": None, "category_name": "Transfer", "category_font_color": "#64748b", "tags": [], "tag_colors": {}, "source_account_id": tr.source_account_id, "destination_account_id": tr.destination_account_id, "source_amount": from_minor(tr.source_amount_minor, tr.source_currency), "destination_amount": from_minor(tr.destination_amount_minor, tr.destination_currency), "source_currency": tr.source_currency, "destination_currency": tr.destination_currency, "destination_account_name": dst.name if dst else ""})
    result.sort(key=lambda x: (x["occurred_on"], x.get("occurred_time", "12:00"), x["id"]))
    return result

@app.get("/api/reports/summary")
def report_summary(date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db)):
    stmt = select(Transaction)
    if date_from: stmt = stmt.where(Transaction.occurred_on >= date_from)
    if date_to: stmt = stmt.where(Transaction.occurred_on <= date_to)
    rows = db.scalars(stmt).all(); totals = {}
    for t in rows:
        bucket = totals.setdefault(t.currency, {"currency": t.currency, "income": 0, "expense": 0, "net": 0})
        bucket[t.kind] += t.amount_minor
    result = []
    for item in totals.values():
        c = item["currency"]; item["income"] = from_minor(item["income"], c); item["expense"] = from_minor(item["expense"], c); item["net"] = from_minor(int(Decimal(item["income"])*(10**scale(c)))-int(Decimal(item["expense"])*(10**scale(c))), c); result.append(item)
    by_category = {}
    for t in rows:
        if t.kind != "expense": continue
        category_label = (f"{t.category.parent.name} > {t.category.name}" if t.category.parent_id and t.category.parent else t.category.name) if t.category else "Uncategorized"
        key = (category_label, t.currency)
        by_category[key] = by_category.get(key, 0) + t.amount_minor
    return {"by_currency": sorted(result, key=lambda x:x["currency"]), "expenses_by_category": [{"category": k[0], "currency": k[1], "amount": from_minor(v,k[1])} for k,v in sorted(by_category.items())], "note": "Amounts are grouped by currency and are not added across currencies."}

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

def _make_backup_bundle() -> bytes:
    if not _is_unlocked or not _crypto_key or not AUTH_PATH.exists():
        raise HTTPException(423, "Unlock the app before creating a backup.")
    config = json.loads(AUTH_PATH.read_text(encoding="utf-8"))
    bundle = {
        "format": 1,
        "kdf": "PBKDF2-HMAC-SHA256-600000",
        "salt": config["salt"],
        "encrypted_database": base64.b64encode(DB_PATH.read_bytes()[len(DB_MAGIC):]).decode("ascii"),
    }
    return BACKUP_MAGIC + json.dumps(bundle, separators=(",", ":")).encode("utf-8")

@app.post("/api/backup")
def backup_database():
    """Create a password-portable encrypted backup in the app's backup folder."""
    backup_dir = DATA_DIR / "backups"; backup_dir.mkdir(exist_ok=True)
    dest = backup_dir / f"my-finance-{datetime.now().strftime('%Y%m%d-%H%M%S')}.mfbak"
    dest.write_bytes(_make_backup_bundle())
    return {"path": str(dest), "message": "Encrypted backup created."}

@app.post("/api/backup-dialog")
def backup_database_dialog():
    """Open a native Save As dialog on the local computer running the app."""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
        try:
            selected = filedialog.asksaveasfilename(
                title="Backup My Finance Database", defaultextension=".mfbak",
                initialfile=f"my-finance-{datetime.now().strftime('%Y%m%d-%H%M%S')}.mfbak",
                filetypes=[("My Finance Encrypted Backup", "*.mfbak"), ("All Files", "*.*")])
        finally:
            root.destroy()
    except Exception as exc:
        raise HTTPException(500, f"Could not open the file save dialog: {exc}")
    if not selected:
        return {"cancelled": True, "message": "Backup cancelled."}
    Path(selected).write_bytes(_make_backup_bundle())
    return {"cancelled": False, "path": selected, "message": "Encrypted backup saved."}

@app.post("/api/import-db")
def import_database(data: ImportDatabaseIn):
    """Import a backup and always encrypt it with the currently configured app key."""
    global _is_unlocked, _crypto_key
    if not _is_unlocked or not _crypto_key or not AUTH_PATH.exists():
        raise HTTPException(423, "Unlock My Finance before importing a database.")
    try:
        raw = base64.b64decode(data.data_base64, validate=True)
    except Exception:
        raise HTTPException(400, "The selected file is not a valid My Finance backup.")
    if not raw.startswith(BACKUP_MAGIC):
        raise HTTPException(400, "Unsupported backup format. Select a .mfbak file created by Backup DB.")
    try:
        bundle = json.loads(raw[len(BACKUP_MAGIC):].decode("utf-8"))
        if bundle.get("format") != 1 or bundle.get("kdf") != "PBKDF2-HMAC-SHA256-600000": raise ValueError
        backup_salt = base64.b64decode(bundle["salt"], validate=True)
        token = base64.b64decode(bundle["encrypted_database"], validate=True)
    except Exception:
        raise HTTPException(400, "The selected file is damaged or is not a supported encrypted backup.")

    plain = None
    # Backups made with this installation share its salt. Try the active key first so
    # matching-password backups can be imported without asking the user to re-enter it.
    try:
        current_config = json.loads(AUTH_PATH.read_text(encoding="utf-8"))
        current_salt = base64.b64decode(current_config["salt"], validate=True)
    except Exception:
        raise HTTPException(500, "Current password metadata is damaged. Restore a valid security backup before importing.")

    if data.password is None:
        if backup_salt == current_salt:
            try:
                plain = Fernet(_crypto_key).decrypt(token)
            except InvalidToken:
                pass
        if plain is None:
            # This is a normal control-flow response: the UI opens its password dialog.
            raise HTTPException(428, "BACKUP_PASSWORD_REQUIRED")
    else:
        imported_key = _derive_key(data.password, backup_salt)
        try:
            plain = Fernet(imported_key).decrypt(token)
        except InvalidToken:
            raise HTTPException(401, "That password could not decrypt this backup. Check the password and try again.")

    # Validate decrypted bytes before touching the current database or its password.
    try:
        check = sqlite3.connect(":memory:")
        check.deserialize(plain)
        integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        check.close()
        if integrity != "ok" or not {"accounts", "transactions", "categories"}.issubset(tables): raise ValueError
    except Exception:
        raise HTTPException(400, "The decrypted file is not a valid My Finance database.")

    # Keep AUTH_PATH and _crypto_key unchanged. Re-encrypt imported contents using the
    # currently configured password, even when a different backup password was supplied.
    encrypted = DB_MAGIC + Fernet(_crypto_key).encrypt(plain)
    db_tmp = DB_PATH.with_suffix(".import.tmp")
    try:
        db_tmp.write_bytes(encrypted)
        db_tmp.replace(DB_PATH)
        _replace_database(plain)
        _is_unlocked = True
    finally:
        if db_tmp.exists():
            try: db_tmp.unlink()
            except OSError: pass
    return {"imported": True, "message": "Database imported and re-encrypted with your current My Finance password."}

@app.get("/api/settings/storage")
def storage_info(): return {"database_path": str(DB_PATH), "backup_directory": str(DATA_DIR / "backups"), "local_only": True}

@app.post("/api/dev/seed")
def seed_demo(db: Session = Depends(get_db)):
    """Optional demo data; safe to call repeatedly."""
    if db.scalar(select(Account.id).limit(1)): return {"message": "Database already has accounts; no demo data inserted."}
    cash=Account(name="Cash",currency="LKR",account_type="cash",opening_balance_minor=2500000)
    bank=Account(name="Savings",currency="LKR",account_type="bank",opening_balance_minor=10000000)
    usd=Account(name="USD Wallet",currency="USD",account_type="wallet",opening_balance_minor=25000)
    food=Category(name="Groceries",kind="expense"); salary=Category(name="Salary",kind="income"); tag=Tag(name="essential")
    db.add_all([cash,bank,usd,food,salary,tag]); db.flush()
    db.add_all([Transaction(kind="expense",amount_minor=850000,currency="LKR",occurred_on=date.today(),description="Weekly groceries",merchant="Supermarket",account_id=cash.id,category_id=food.id,tags=[tag]),Transaction(kind="income",amount_minor=25000000,currency="LKR",occurred_on=date.today(),description="Monthly salary",merchant="Employer",account_id=bank.id,category_id=salary.id)])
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
