import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    # Segurança de tokens e assinatura da Meta
    VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "").strip()
    WA_TOKEN = os.environ.get("WA_TOKEN", "").strip()
    PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "").strip()
    APP_SECRET = os.environ.get("APP_SECRET", "").strip()
    GRAPH_VERSION = os.environ.get("GRAPH_VERSION", "v26.0").strip()

    # Provedor de IA
    AI_API_KEY = os.environ.get("AI_API_KEY", "").strip()
    AI_MODEL = os.environ.get("AI_MODEL", "gemini-2.5-flash").strip()
    AI_TIMEOUT_SECONDS = int(os.environ.get("AI_TIMEOUT_SECONDS", "12"))

    # Banco SQLite em instance/ (fora do versionamento)
    INSTANCE_DIR = BASE_DIR / "instance"
    DB_PATH = Path(os.environ.get("DB_PATH", str(INSTANCE_DIR / "ark_bot.db")))

    # Regras de atendimento e privacidade
    MAX_HISTORY_MESSAGES = int(os.environ.get("MAX_HISTORY_MESSAGES", "8"))
    DATA_RETENTION_DAYS = int(os.environ.get("DATA_RETENTION_DAYS", "30"))
    BOT_NAME = "Ark"
    COMPANY_NAME = "Arkbit Sistemas"
    HUMAN_HANDOFF_KEYWORDS = (
        "atendente",
        "humano",
        "pessoa",
        "falar com alguem",
        "falar com alguém",
        "suporte humano",
        "gerente",
        "orçamento",
        "orcamento",
    )