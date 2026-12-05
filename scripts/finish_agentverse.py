"""Update source/profile and start the eight already-owned RoomPilot agents.

Uses only the restricted Agentverse API transport. Default is a local plan;
--apply checks ownership and configured secret names before updating anything.
Paid provider calls stay disabled by the separate wiring step.
"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.agentverse_direct import AgentverseClient, owned_agents
from scripts.prepare_avctl import ROLES, SOURCES
from scripts.wire_agentverse import configuration_plan


def merge_source(files, root):
    """Update the five known files while preserving other existing user files."""
    result = [dict(item) for item in files]
    for name in SOURCES:
        value = (Path(root) / name).read_text(encoding="utf-8")
        existing = next((item for item in result if item.get("name") == name), None)
        if existing is None:
            result.append({"name":name,"language":"python","value":value})
        else:
            existing["value"] = value
    return result


def finish(client, root=ROOT):
    root = Path(root)
    plan = configuration_plan(root)
    if len(plan) != 8:
        raise ValueError("The approved deployment requires exactly eight existing agents.")
    owned = {item["address"] for item in owned_agents(client)}
    if any(item["address"] not in owned for item in plan):
        raise ValueError("An agent is not owned by this signed-in account.")
    # Verify all targets before the first source/profile/runtime mutation.
    for item in plan:
        current = client.request("GET",f"/v2/hosting/{item['address']}/secrets")
        names = {entry["name"] if isinstance(entry,dict) else entry for entry in current["secrets"]}
        if not set(item["values"]).issubset(names):
            raise ValueError("Finish role/secret wiring first: " + item["role"])
    results = []
    for item in plan:
        role,address = item["role"],item["address"]
        print("Updating and starting " + role + "...",flush=True)
        code = client.request("GET",f"/v2/hosting/{address}/code")
        files = json.loads(code["code"])
        merged = merge_source(files,root)
        status = client.request("GET",f"/v2/hosting/{address}")
        if merged != files:
            if status.get("running"):
                client.request("POST",f"/v2/hosting/{address}/stop")
            client.request("PUT",f"/v2/hosting/{address}/code",{"code":json.dumps(merged)})
            status["running"] = False
        if role == "concierge":
            name = "RoomPilot Concierge"
            readme = (root/"AGENT_PROFILE.md").read_text(encoding="utf-8")
            description = "Plan kitchen appliance upgrades from a photo: sourced products, budget review, retailer photos, and a saved planning cart in ASI:One. Demo access required."
        else:
            name = "RoomPilot " + ROLES[role]
            index = list(ROLES).index(role) + 2
            readme = (root/"dist/agentverse"/f"{index:02d}_{role}"/"README.md").read_text(encoding="utf-8")
            description = "Internal " + ROLES[role] + " specialist for RoomPilot. Accepts work from the configured Concierge."
        if len(name)>32:
            raise ValueError("Agent name exceeds the documented profile limit.")
        client.request("PUT",f"/v2/agents/{address}",{"address":address,"name":name,"profile":{"description":description,"readme":readme}})
        if not status.get("running"):
            status = client.request("POST",f"/v2/hosting/{address}/start")
        for attempt in range(10):
            if status.get("running") and status.get("compiled"):
                break
            time.sleep(1)
            status = client.request("GET",f"/v2/hosting/{address}")
        if not status.get("running") or not status.get("compiled"):
            raise RuntimeError("Startup was not verified for " + role)
        results.append({"role":role,"address":address,"running":True,"compiled":True})
        (root/"var/deployment-state.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf-8")
        print("Verified running and compiled: " + role,flush=True)
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    if not args.apply:
        print("Planned: update source/profile and start eight already-owned agents. No network requests made.")
        return
    finish(AgentverseClient())


if __name__=="__main__":
    main()
