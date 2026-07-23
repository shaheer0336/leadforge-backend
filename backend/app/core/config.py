from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "LeadForge AI API"
    app_env: str = "development"
    app_port: int = 8000
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    jwt_secret_key: str = "change-me-in-env"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    otp_expire_minutes: int = 10

    smtp_host: str = Field(default="", description="SMTP server hostname (e.g. smtp.gmail.com).")
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str = Field(default="", description="SMTP login username (often full email).")
    smtp_password: str = Field(default="", description="SMTP password or app password.")
    smtp_use_tls: bool = Field(
        default=True,
        description="Use STARTTLS after connect (typical for port 587).",
    )
    smtp_use_ssl: bool = Field(
        default=False,
        description="Use implicit SSL (SMTP_SSL, typical for port 465). Disables STARTTLS.",
    )
    smtp_timeout_seconds: float = Field(default=30.0, ge=5.0, le=120.0)

    email_from: str = Field(
        default="",
        description='Envelope From, e.g. "LeadForge <you@gmail.com>".',
    )
    email_otp_max_retries: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Retries for transient SMTP/network failures when sending OTP.",
    )
    email_otp_retry_base_seconds: float = Field(
        default=0.5,
        ge=0.1,
        le=30.0,
        description="Base delay (exponential backoff) between OTP email retries.",
    )
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        description="Comma-separated browser origins allowed for CORS (Next.js dev server).",
        validation_alias=AliasChoices("CORS_ORIGINS", "cors_origins"),
    )
    frontend_public_url: str = Field(
        default="http://localhost:3000",
        description="Public URL of the Next.js app (used in client welcome emails).",
    )
    max_verticals_per_client: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Module 06: maximum verticals each client may create.",
    )
    nominatim_user_agent: str = Field(
        default="LeadForgeAI/1.0 (internal use - contact via product owner)",
        description="Required by Nominatim usage policy. Must be ASCII-only (HTTP headers).",
    )
    gemini_api_key: str = Field(
        default="",
        description="Google Gemini API key (AI Studio / Google AI API).",
    )
    gemini_model: str = Field(
        default="gemini-3.1-flash-lite",
        description="Primary Gemini model for Module 07 strategy generation.",
    )
    gemini_fallback_model: str = Field(
        default="gemini-2.5-flash",
        description="Fallback Gemini model if the primary model is unavailable.",
    )
    gemini_timeout_seconds: float = Field(
        default=20.0,
        ge=5.0,
        le=120.0,
        description="HTTP timeout for Gemini requests.",
    )
    gemini_retry_attempts: int = Field(
        default=3,
        ge=1,
        le=5,
        description="Total attempts for Gemini calls (includes first attempt).",
    )
    gemini_repair_attempts: int = Field(
        default=1,
        ge=0,
        le=3,
        description="Attempts to repair malformed Gemini output JSON.",
    )
    serpapi_api_key: str = Field(
        default="",
        description="Module 08: SerpApi key for Google Maps local business discovery.",
    )
    apollo_api_key: str = Field(
        default="",
        description="Module 08: Apollo.io API key for B2B people/company search.",
    )
    hunter_api_key: str = Field(
        default="",
        description="Module 08: Hunter.io API key for domain email enrichment (optional).",
    )
    lead_gen_max_queries: int = Field(
        default=5,
        ge=1,
        le=12,
        description="Module 08: max strategy search queries per job when dual_source is false.",
    )
    lead_gen_dual_source: bool = Field(
        default=True,
        description="Module 08: run one Google Maps + one Google Organic search per job (2 credits).",
    )
    lead_gen_scrape_timeout_seconds: float = Field(
        default=30.0,
        ge=5.0,
        le=120.0,
        description="Module 08: max seconds to scrape a single business website for email.",
    )

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
