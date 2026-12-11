from datetime import datetime, timezone
from pathlib import Path
from decimal import Decimal

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[1] / ".env", extra="ignore")
    app_env: str = "development"
    database_url: str = ""
    db_host: str = "localhost"
    db_port: int = 3306
    db_name: str = "dress_shop"
    db_user: str = "root"
    db_password: str = "root"
    db_ssl_ca: str = ""
    frontend_url: str = "http://localhost:5173"
    session_secret: str = ""
    admin_email: str = ""
    admin_password: str = ""
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    delivery_charge: Decimal = Decimal("0")

    @property
    def payment_mode(self) -> str:
        if self.razorpay_key_secret:
            if self.razorpay_key_id.startswith("rzp_live_"):
                return "live"
            if self.razorpay_key_id.startswith("rzp_test_"):
                return "test"
        return "unavailable"


settings = Settings()
if settings.app_env == "production" and (
    len(settings.session_secret) < 32 or settings.database_url.startswith("sqlite")
):
    raise RuntimeError("Production requires MySQL and a strong SESSION_SECRET.")

url = settings.database_url or URL.create(
    "mysql+pymysql", username=settings.db_user, password=settings.db_password,
    host=settings.db_host, port=settings.db_port, database=settings.db_name,
    query={"charset": "utf8mb4", **({"ssl_ca": settings.db_ssl_ca} if settings.db_ssl_ca else {})},
)
engine_options = {}
if str(url).startswith("mysql"):
    engine_options["isolation_level"] = "READ COMMITTED"

if settings.app_env == "production" and str(url).startswith("mysql"):
    # Keep a small number of TLS connections warm per Vercel instance.
    engine_options.update(pool_size=2, max_overflow=2, pool_timeout=5,
                          pool_recycle=300, pool_use_lifo=True)
else:
    engine_options["poolclass"] = NullPool

engine = create_engine(url, pool_pre_ping=True, **engine_options)
Session = sessionmaker(engine, expire_on_commit=False)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def sqlite_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")


class Base(DeclarativeBase):
    pass


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def database():
    with Session() as session:
        yield session

