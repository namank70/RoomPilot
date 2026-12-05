"""Wire owned RoomPilot agents using AVCTL secrets, with paid calls disabled.

Default is a plan showing secret names only. --apply writes the configuration.
Secret values are sent on stdin, never through command arguments or logs.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tomllib

from bech32 import bech32_decode
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.prepare_avctl import ROLES, role_secrets


def address_is_valid(value):
    prefix, data = bech32_decode(value)
    return prefix == "agent" and data is not None


def configuration_plan(root):
    root = Path(root)
    config = {**dotenv_values(root / ".env.example"), **dotenv_values(root / ".env")}
    concierge = config.get("CONCIERGE_ADDRESS", "")
    if not address_is_valid(concierge):
        raise ValueError("A valid existing Concierge address is required.")
    workspace = tomllib.loads((root / "var/avctl-specialists/.avctl/config.toml").read_text(encoding="utf-8"))
    addresses = {"concierge": concierge}
    for item in workspace["agent"]:
        role, address = item["path"], item.get("address", "")
        if role not in ROLES:
            raise ValueError("Unknown specialist role in workspace configuration.")
        if address:
            if not address_is_valid(address):
                raise ValueError("An invalid specialist address was found.")
            addresses[role] = address
    if len(addresses) != len(set(addresses.values())):
        raise ValueError("Two roles share the same address; refusing to overwrite roles.")
    plan = []
    for role in ROLES:
        if role in addresses:
            plan.append({"role": role, "address": addresses[role], "values": role_secrets(role, config)})
    values = {"AGENT_ROLE": "concierge", "LOCAL_AGENT": "false", "ENABLE_PAID_CALLS": "false",
        "ENABLE_PAYMENT_DEMO": "false", "RECOVERY_ADDRESS": "",
        **{role.upper() + "_ADDRESS": address for role, address in addresses.items()}}
    if config.get("AGENTVERSE_API_KEY"):
        values["AGENTVERSE_API_KEY"] = config["AGENTVERSE_API_KEY"]
    plan.append({"role": "concierge", "address": concierge, "values": values})
    return plan


def run_avctl(cli, args, *, input=None):
    result = subprocess.run([str(cli), *args], input=input, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=45)
    if result.returncode:
        # CLI errors can echo inputs. Keep values and unfiltered output private.
        raise RuntimeError(f"AVCTL {' '.join(args[:3])} failed (exit {result.returncode}); no secret values were displayed.")
    return result.stdout


def apply_plan(cli, plan, run=run_avctl):
    owned = json.loads(run(cli, ["agent", "list", "--type", "hosted", "--json"]))
    owned_addresses = {item["address"] for item in owned}
    if any(item["address"] not in owned_addresses for item in plan):
        raise ValueError("A target is not owned by this signed-in account. No secrets were changed.")
    for item in plan:
        for name, value in item["values"].items():
            run(cli, ["hosting", "secret", "set", item["address"], name, "--file", "-"], input=str(value))
        raw_names = json.loads(run(cli, ["hosting", "secret", "list", item["address"], "--json"]))
        entries = raw_names.get("secrets", []) if isinstance(raw_names, dict) else raw_names
        names = {entry if isinstance(entry, str) else entry.get("name", entry.get("key")) for entry in entries}
        if not set(item["values"]).issubset(names):
            raise RuntimeError("Configuration names could not be verified for " + item["role"])
        print(f"Configured and verified {item['role']}: {len(item['values'])} secret names; paid calls disabled.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--role", action="append", choices=[*ROLES, "concierge"], help="Configure only the selected role(s)")
    args = parser.parse_args()
    plan = configuration_plan(ROOT)
    if args.role:
        plan = [item for item in plan if item["role"] in args.role]
    if not args.apply:
        for item in plan:
            print(item["role"] + ": " + ", ".join(item["values"]))
        return
    apply_plan(ROOT / "tmp/avctl/avctl.exe", plan)


if __name__ == "__main__":
    main()
