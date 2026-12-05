"""Conservative release check: source code presence is not live verification.

Fill a private submission.json after actual tests. This script never deploys,
publishes, submits a form, calls paid APIs, or marks live evidence automatically.
"""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse


def https_url(value, domain=None):
    if not isinstance(value, str): return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.hostname) and (not domain or parsed.hostname == domain or parsed.hostname.endswith("." + domain))


def audit(root: Path, manifest: dict):
    live = manifest.get("live_verified", {})
    address = manifest.get("concierge_address", "")
    profiles = manifest.get("agent_profile_urls", [])
    chats = manifest.get("asi_shared_chat_urls", [])
    checks = {
        "Agentverse registration": bool(address.startswith("agent1") and any(https_url(u, "agentverse.ai") for u in profiles) and live.get("agent_registered")),
        "ACP round trip in ASI:One": live.get("acp") is True,
        "ASI:One discovery": live.get("discoverable") is True,
        "Primary workflow completes inside ASI:One": bool(live.get("primary_workflow_in_asi") and any(https_url(u, "asi1.ai") for u in chats)),
        "Meaningful real tool execution": live.get("real_tools") is True,
        "Public GitHub repository": bool(https_url(manifest.get("repository_url"), "github.com") and live.get("repository_public")),
        "Demo video": https_url(manifest.get("demo_video_url")),
        "Project writeup": https_url(manifest.get("writeup_url")),
        "Team size from one to four": type(manifest.get("team_size")) is int and 1 <= manifest["team_size"] <= 4,
        "Profile has actual agent address": bool(address and address in (root / "AGENT_PROFILE.md").read_text(encoding="utf-8") and "ADD_THE_REAL_" not in (root / "AGENT_PROFILE.md").read_text(encoding="utf-8")),
    }
    bonuses = {"Multi-agent collaboration": live.get("multi_agent") is True,
        "Interactive cards": live.get("cards") is True, "Recovery demonstration": live.get("recovery") is True,
        "Agent Payment Protocol": live.get("payment_protocol") is True}
    return {"ready_for_submission": all(checks.values()), "required_evidence": checks,
        "verified_bonus_evidence": bonuses,
        "submission_complete": bool(all(checks.values()) and manifest.get("submission_confirmed")
            and manifest.get("all_teammates_joined") and manifest.get("devpost_submitted")
            and https_url(manifest.get("devpost_event_url"), "devpost.com"))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="submission.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    path = root / args.manifest
    if not path.exists(): path = root / "submission.example.json"
    result = audit(root, json.loads(path.read_text(encoding="utf-8")))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for name, ok in result["required_evidence"].items():
            print(("VERIFIED: " if ok else "PENDING: ") + name)
        print("READY FOR SUBMISSION" if result["ready_for_submission"] else "NOT SUBMISSION-READY: live evidence or deliverables are still missing.")
    return 0 if result["ready_for_submission"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
