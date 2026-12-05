"""Prepare seven specialists for the eight-agent deployment; no cloud calls.

The existing Concierge is kept separate. Provider keys are read from the private
root .env, restricted to roles that need them, and never printed or packaged.
"""
import argparse
import getpass
import json
from pathlib import Path
import shutil

from dotenv import dotenv_values, set_key


ROLES = {
    "analyst": "Room Analyst",
    "stylist": "Style Planner",
    "scout": "Product Scout",
    "budget": "Budget Planner",
    "reviewer": "Compatibility Reviewer",
    "visualizer": "Product Gallery",
    "cart": "Cart Agent",
}
SOURCES = ("agent.py", "roompilot_models.py", "roompilot_core.py", "roompilot_cards.py", "roompilot_payments.py")
CLAUDE_FIELDS = ("ANTHROPIC_API_KEY", "CLAUDE_MODEL", "ANTHROPIC_VERSION", "MAX_CLAUDE_CALLS_PER_JOB", "MAX_WEB_SEARCHES")


def role_secrets(role, config):
    values = {"AGENT_ROLE": role, "CONCIERGE_ADDRESS": config["CONCIERGE_ADDRESS"],
        "LOCAL_AGENT": "false", "ENABLE_PAID_CALLS": "false", "ENABLE_PAYMENT_DEMO": "false"}
    fields = []
    if role in {"analyst", "stylist", "scout"}:
        fields += CLAUDE_FIELDS
    for field in fields:
        if config.get(field):
            values[field] = config[field]
    return values


def prepare_workspace(root):
    root = Path(root).resolve()
    config = {**dotenv_values(root / ".env.example"), **dotenv_values(root / ".env")}
    address = config.get("CONCIERGE_ADDRESS", "")
    from bech32 import bech32_decode
    prefix, data = bech32_decode(address)
    if prefix != "agent" or data is None:
        raise ValueError("Set the valid existing CONCIERGE_ADDRESS in .env first.")
    destination = root / "var" / "avctl-specialists"
    destination.mkdir(parents=True, exist_ok=True)
    for index, (role, title) in enumerate(ROLES.items(), 2):
        folder = destination / role
        folder.mkdir(exist_ok=True)
        for filename in SOURCES:
            shutil.copy2(root / filename, folder / filename)
        profile = root / "dist" / "agentverse" / f"{index:02d}_{role}" / "README.md"
        shutil.copy2(profile, folder / "README.md")
        (folder / "pyproject.toml").write_text(
            f'[project]\nname = "roompilot-{role}"\nversion = "0.1.0"\n'
            f'description = "RoomPilot {title}: a specialist in the kitchen planning workflow."\n'
            'requires-python = ">=3.11"\ndependencies = ["uagents==0.25.5", "uagents-core==0.4.9", '
            '"httpx>=0.27,<1", "python-dotenv>=1,<2", "pydantic>=2,<3"]\n', encoding="utf-8")
        # JSON quoted values are valid dotenv strings and avoid literal newlines.
        values = role_secrets(role, config)
        text = "\n".join(key + "=" + json.dumps(value) for key, value in values.items()) + "\n"
        (folder / ".secrets").write_text(text, encoding="utf-8")
        # Keep role/transport flags in .env too. v0.2.0 did not upload .secrets
        # during the observed workspace deployment; wire_agentverse sets them
        # explicitly through stdin. Credentials never go into uploaded code.
        public_fields = ("AGENT_ROLE", "CONCIERGE_ADDRESS", "LOCAL_AGENT", "ENABLE_PAID_CALLS", "ENABLE_PAYMENT_DEMO")
        (folder / ".env").write_text("\n".join(key + "=" + values[key] for key in public_fields) + "\n", encoding="utf-8")
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt-claude-key", action="store_true", help="Read a Claude key privately and save it to .env")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    if args.prompt_claude_key:
        if not (root / ".env").exists():
            shutil.copy2(root / ".env.example", root / ".env")
        value = getpass.getpass("Claude API key (input hidden; Enter keeps the current value): ").strip()
        if value:
            set_key(root / ".env", "ANTHROPIC_API_KEY", value, quote_mode="always")
    result = prepare_workspace(root)
    print(f"Prepared 7 specialist projects in {result}")
    print("All paid calls remain disabled. The existing Concierge was not changed on Agentverse.")
    print("Private .env and .secrets files stay outside the source archive.")


if __name__ == "__main__":
    main()
