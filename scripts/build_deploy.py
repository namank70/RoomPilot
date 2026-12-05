"""Prepare eight hosted Agentverse projects; copies source, never real secrets."""
from pathlib import Path
import shutil
from dotenv import dotenv_values

root = Path(__file__).resolve().parent.parent
roles = ("concierge", "analyst", "stylist", "scout", "budget", "reviewer", "visualizer", "cart")
public_config = dotenv_values(root / ".env.example")
responsibilities = {
    "analyst": "Analyze the kitchen image and record visible appliances and unknown measurements.",
    "stylist": "Prepare appliance finishes, a palette, and product-search terms.",
    "scout": "Source real retailer product listings, images, and labeled price quotes.",
    "budget": "Choose a complete appliance combination within the user's budget.",
    "reviewer": "Check quote completeness and flag unverified fit and installation details.",
    "visualizer": "Check retailer product photographs and preserve product source links.",
    "cart": "Save the approved appliance selection, source links, quantities, and subtotal.",
    "recovery": "Preserve completed work and explain failures without automatic paid retries.",
}
sources = ("agent.py", "roompilot_models.py", "roompilot_core.py", "roompilot_cards.py", "roompilot_payments.py")
# Preserve retired generated deployments outside the active eight-project set.
retired = (root / "dist" / "agentverse" / "08_checkout").resolve()
if retired.exists():
    from uuid import uuid4
    archived = (root / "tmp" / "retired_deploy" / ("08_checkout_" + uuid4().hex[:8])).resolve()
    assert retired.is_relative_to(root.resolve()) and archived.is_relative_to(root.resolve())
    archived.parent.mkdir(parents=True, exist_ok=True)
    retired.rename(archived)
retired_recovery = (root / "dist" / "agentverse" / "09_recovery").resolve()
if retired_recovery.exists():
    from uuid import uuid4
    archived = (root / "tmp" / "retired_deploy" / ("09_recovery_" + uuid4().hex[:8])).resolve()
    assert retired_recovery.is_relative_to(root.resolve()) and archived.is_relative_to(root.resolve())
    archived.parent.mkdir(parents=True, exist_ok=True)
    retired_recovery.rename(archived)
for index, role in enumerate(roles, 1):
    destination = root / "dist" / "agentverse" / f"{index:02d}_{role}"
    destination.mkdir(parents=True, exist_ok=True)
    for filename in sources:
        shutil.copy2(root / filename, destination / filename)
    env = (root / ".env.example").read_text(encoding="utf-8").replace("AGENT_ROLE=concierge", "AGENT_ROLE=" + role)
    (destination / "secrets-template.txt").write_text(env, encoding="utf-8")
    if role == "concierge":
        profile = (root / "AGENT_PROFILE.md").read_text(encoding="utf-8")
    else:
        profile = (f"# RoomPilot {role.title()}\n\n{responsibilities[role]}\n\n"
            "Internal specialist in the eight-agent RoomPilot workflow. Start the user-facing workflow through the RoomPilot Concierge in ASI:One. "
            "This specialist accepts signed requests only from its configured Concierge.\n\n"
            "Agent address: " + (public_config.get(role.upper() + "_ADDRESS") or "ADD_THE_REAL_AGENT_ADDRESS_BEFORE_SUBMISSION") + "\n\n"
            "![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)\n"
            "![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)\n")
    (destination / "README.md").write_text(profile, encoding="utf-8")
    (destination / "UPLOAD_INSTRUCTIONS.md").write_text(f"Upload the five .py files. Set AGENT_ROLE={role}. Configure secrets using DEPLOY_AGENTVERSE.md. "
        "Use README.md as this agent's profile after replacing its actual address. Never publish filled secrets.\n", encoding="utf-8")
print("Prepared 8 hosted-agent folders in dist/agentverse. No API keys were copied.")
