"""Read local configuration; report readiness without revealing secret values."""
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
from dotenv import load_dotenv
load_dotenv(root / ".env")
from roompilot_core import Settings

settings = Settings.from_env()
for label, ready in (("Claude API", bool(settings.anthropic_key)),
    ("Image editing API", bool(settings.gemini_key if settings.image_provider == "gemini" else settings.openai_key)),
    ("Agentverse image storage", bool(settings.storage_key)),
    ("Demo access code", bool(settings.access_code)), ("Paid calls enabled", settings.enabled)):
    print(f"{label}: {'ready' if ready else 'needs configuration'}")
