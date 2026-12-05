"""Create local secrets file without printing API keys or changing existing values."""
import secrets
from pathlib import Path

root = Path(__file__).resolve().parent.parent
path = root / ".env"
if not path.exists():
    path.write_text((root / ".env.example").read_text(encoding="utf-8"), encoding="utf-8")
text = path.read_text(encoding="utf-8")
if "ROOMPILOT_ACCESS_CODE=\n" in text:
    text = text.replace("ROOMPILOT_ACCESS_CODE=\n", "ROOMPILOT_ACCESS_CODE=roompilot-" + secrets.token_hex(12) + "\n")
    path.write_text(text, encoding="utf-8")
print("Configuration is ready in .env. API keys remain private.")
