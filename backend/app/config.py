from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent  # your .env lives here (EMAILAGENT/.env)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    database_url: str = f"sqlite:///{BACKEND_DIR / 'data.db'}"
    template_path: str = str(BACKEND_DIR / "app" / "templates" / "branch_template.json")

    # Email: "mock" keeps everything in memory (dev/demo); "live" uses IMAP + SMTP.
    email_mode: str = "mock"
    imap_host: str = ""
    imap_port: int = 993
    imap_user: str = ""
    imap_password: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    from_address: str = "branch-onboarding@example.com"
    poll_enabled: bool = False
    poll_interval_seconds: int = 60

    # Security
    inbound_api_key: str = ""          # if set, POST /api/inbound needs header X-Api-Key
    allowed_sender_domains: str = ""   # comma separated; empty = accept anyone
    cors_origins: str = "http://localhost:5173"

    # ERP: "mock" uses an in-memory fake; "live" calls erp_base_url
    erp_mode: str = "mock"
    erp_base_url: str = ""
    erp_api_key: str = ""

    # Workflow
    max_clarification_rounds: int = 3

    # Optional LLM fallback for emails with no "field: value" lines
    llm_provider: str = "none"         # none | groq | gemini
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_domains(self) -> list[str]:
        return [d.strip().lower() for d in self.allowed_sender_domains.split(",") if d.strip()]


settings = Settings()
