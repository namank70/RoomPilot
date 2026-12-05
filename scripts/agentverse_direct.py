"""Restricted Agentverse-only setup alternative; no AVCTL or telemetry calls.

Default prints a configuration plan without network access. --status reads the
owned agents. --apply wires their secrets. The HTTPS transport pins the origin,
rejects redirects, and uses the existing Agentverse login only for that service.
"""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.wire_agentverse import configuration_plan

ADDRESS = r"agent1[a-z0-9]{59,60}"
ROUTES = {
    "GET": [r"/v2/hosting", rf"/v2/hosting/{ADDRESS}(?:/secrets|/code)?", rf"/v2/agents/{ADDRESS}"],
    "PUT": [rf"/v2/hosting/{ADDRESS}/(?:code|secrets/[A-Z][A-Z0-9_]*)", rf"/v2/agents/{ADDRESS}"],
    "POST": [rf"/v2/hosting/{ADDRESS}/(?:start|stop)"],
}


class AgentverseClient:
    def __init__(self, runner=subprocess.run):
        self.runner = runner

    def request(self, method, path, body=None):
        if not any(re.fullmatch(pattern, path) for pattern in ROUTES.get(method, [])):
            raise ValueError("Request is outside the restricted Agentverse setup API.")
        shell = shutil.which("pwsh") or shutil.which("powershell")
        if not shell:
            raise RuntimeError("PowerShell is required for the restricted HTTPS transport.")
        environment = {**os.environ, "POWERSHELL_TELEMETRY_OPTOUT":"1", "DOTNET_CLI_TELEMETRY_OPTOUT":"1"}
        result = self.runner([shell, "-NoLogo", "-NoProfile", "-NonInteractive", "-File",
            str(ROOT / "scripts/Agentverse-Request.ps1")], input=json.dumps({"method":method,"path":path,"body":body,"response_encoding":"base64"}),
            text=True, capture_output=True, encoding="utf-8", errors="replace", timeout=40, env=environment)
        if result.returncode:
            raise RuntimeError("Agentverse-only request failed; response text and credentials were withheld.")
        if not result.stdout.strip():
            return None
        # Avoid console line wrapping corrupting large code responses on Windows.
        decoded = base64.b64decode("".join(result.stdout.split()), validate=True).decode("utf-8")
        return json.loads(decoded)


def owned_agents(client):
    data = client.request("GET", "/v2/hosting")
    if isinstance(data, dict):
        if data.get("next_cursor"):
            raise RuntimeError("Agent list is paginated; refusing incomplete ownership verification.")
        return data["items"]
    return data


def wire_owned(client, plan):
    owned = {item["address"] for item in owned_agents(client)}
    if any(item["address"] not in owned for item in plan):
        raise ValueError("A planned agent is not owned by the signed-in account; no changes were made.")
    for item in plan:
        address = item["address"]
        for name, value in item["values"].items():
            client.request("PUT", f"/v2/hosting/{address}/secrets/{name}", {"secret":str(value)})
        result = client.request("GET", f"/v2/hosting/{address}/secrets")
        names = {entry["name"] if isinstance(entry, dict) else entry for entry in result["secrets"]}
        if not set(item["values"]).issubset(names):
            raise RuntimeError("Agentverse configuration verification failed for " + item["role"])
        print("Configured and verified " + item["role"] + "; paid calls disabled.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--status", action="store_true")
    action.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    plan = configuration_plan(ROOT)
    if args.status:
        for item in owned_agents(AgentverseClient()):
            print(json.dumps({"address":item["address"],"running":item.get("running"),"compiled":item.get("compiled")}))
    elif args.apply:
        wire_owned(AgentverseClient(), plan)
    else:
        for item in plan:
            print(item["role"] + ": " + ", ".join(item["values"]))
        print("Network access: none. Applying this plan is a separate explicit action.")


if __name__ == "__main__":
    main()
