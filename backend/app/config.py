"""Runtime settings, read from the repo-root .env file (see .env.example)."""
from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
ASSETS_DIR = Path(__file__).resolve().parent / "assets"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"),),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_dir: str = str(REPO_ROOT / "data")
    database_url: str = ""  # empty -> SQLite file in data_dir
    public_base_url: str = "http://localhost:8000"
    demo_mode: bool = True
    autopilot: bool = True  # demo: simulator didis auto-reply to routine questions
    admin_password: str = ""  # required to wipe chats/orders (demo reset); empty = reset disabled

    # LLM (Google Gemini, free tier)
    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-latest"
    gemini_fast_model: str = "gemini-flash-lite-latest"
    llm_disabled: bool = False

    # Speech (Sarvam AI)
    sarvam_api_key: str = ""
    sarvam_stt_model: str = "saaras:v3"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_speaker: str = "priya"

    # WhatsApp Cloud API
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = "didisaathi"
    whatsapp_app_secret: str = ""
    whatsapp_api_version: str = "v21.0"

    # Razorpay (test mode only)
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # Real phones used in the demo (country code, no +), e.g. 919876543210
    demo_leader_phone: str = ""
    demo_buyer_phone: str = ""
    demo_member_phone: str = ""

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(Path(self.data_dir) / 'didi.db').as_posix()}"

    @property
    def media_dir(self) -> Path:
        p = Path(self.data_dir) / "media"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def gemini_enabled(self) -> bool:
        return bool(self.gemini_api_key) and not self.llm_disabled

    @property
    def sarvam_enabled(self) -> bool:
        return bool(self.sarvam_api_key)

    @property
    def whatsapp_enabled(self) -> bool:
        return bool(self.whatsapp_token and self.whatsapp_phone_number_id)

    @property
    def razorpay_enabled(self) -> bool:
        return bool(self.razorpay_key_id and self.razorpay_key_secret) and self.razorpay_key_id.startswith("rzp_test_")


settings = Settings()
os.makedirs(settings.data_dir, exist_ok=True)
# On Render the public address is provided automatically; use it unless PUBLIC_BASE_URL was set on purpose.
if settings.public_base_url in ("", "http://localhost:8000") and os.environ.get("RENDER_EXTERNAL_URL"):
    settings.public_base_url = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")


class Drills:
    """Failure drills toggled from the Settings screen (demo only)."""

    stt_off: bool = False
    tts_off: bool = False
    llm_off: bool = False
    whatsapp_off: bool = False


drills = Drills()
