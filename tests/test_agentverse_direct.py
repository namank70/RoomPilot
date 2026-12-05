import json
import base64
from types import SimpleNamespace

import pytest

from scripts.agentverse_direct import AgentverseClient, wire_owned
from scripts.finish_agentverse import merge_source

ADDRESS = "agent1qv9sfr6smrt2ptrchx726r480cw852y8kqkkrxk3v88mhhw50cktgwlgtvr"


@pytest.mark.parametrize("method,path", [
    ("GET","https://unrelated.example/telemetry"),
    ("PUT","//unrelated.example/data"),
    ("DELETE",f"/v2/hosting/{ADDRESS}"),
    ("POST","/v2/subscriptions/checkout"),
    ("GET",f"/v2/hosting/{ADDRESS}/code?redirect=https://unrelated.example"),
])
def test_direct_transport_rejects_other_hosts_and_unrelated_actions_before_execution(method,path):
    def runner(*args,**kwargs):
        pytest.fail("A rejected route must never start the transport")
    with pytest.raises(ValueError):
        AgentverseClient(runner).request(method,path)


def test_direct_transport_has_no_cli_and_keeps_secret_values_on_stdin():
    def runner(command, **kwargs):
        assert not any("avctl.exe" in item.lower() for item in command)
        assert "-NoProfile" in command
        assert kwargs["env"]["POWERSHELL_TELEMETRY_OPTOUT"] == "1"
        assert kwargs["env"]["DOTNET_CLI_TELEMETRY_OPTOUT"] == "1"
        assert "private-provider-key" not in " ".join(command)
        assert json.loads(kwargs["input"])["body"] == {"secret":"private-provider-key"}
        return SimpleNamespace(returncode=0,stdout=base64.b64encode(b'{"name":"ANTHROPIC_API_KEY"}').decode())
    result = AgentverseClient(runner).request("PUT",f"/v2/hosting/{ADDRESS}/secrets/ANTHROPIC_API_KEY",{"secret":"private-provider-key"})
    assert result["name"] == "ANTHROPIC_API_KEY"


def test_direct_transport_preserves_large_responses_despite_console_wrapping():
    value = {"code": "x" * 90000 + "\nnext line"}
    encoded = base64.b64encode(json.dumps(value).encode()).decode()
    wrapped = "\n".join(encoded[index:index+32700] for index in range(0,len(encoded),32700))
    def runner(*args, **kwargs):
        return SimpleNamespace(returncode=0,stdout=wrapped)
    assert AgentverseClient(runner).request("GET",f"/v2/hosting/{ADDRESS}/code") == value


def test_direct_wiring_rejects_unowned_targets_before_mutation():
    class Client:
        def request(self,method,path,body=None):
            assert method == "GET" and path == "/v2/hosting"
            return {"items":[]}
    with pytest.raises(ValueError,match="not owned"):
        wire_owned(Client(),[{"role":"analyst","address":ADDRESS,"values":{"AGENT_ROLE":"analyst"}}])


def test_source_update_preserves_unrelated_user_files(tmp_path):
    from scripts.prepare_avctl import SOURCES
    for name in SOURCES:
        (tmp_path/name).write_text("# new " + name,encoding="utf-8")
    original=[{"name":"agent.py","language":"python","value":"# old"},
        {"name":"module_1.py","language":"python","value":"# keep this"}]
    merged=merge_source(original,tmp_path)
    assert next(item for item in merged if item["name"]=="module_1.py")["value"]=="# keep this"
    assert next(item for item in merged if item["name"]=="agent.py")["value"]=="# new agent.py"
    assert original[0]["value"]=="# old"
