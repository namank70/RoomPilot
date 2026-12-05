"""Use real uAgents protocol schemas with an offline Agent constructor."""
import asyncio
import importlib
import json
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest
import uagents

from roompilot_models import Job, RoomPilotError


class Memory:
    def __init__(self):
        self.values = {}
    def get(self, key):
        return self.values.get(key)
    def set(self, key, value):
        self.values[key] = value


class OfflineAgent:
    def __init__(self, *args, **kwargs):
        self.protocols = []
    def include(self, protocol, **kwargs):
        self.protocols.append(protocol)


@pytest.fixture
def hosted(monkeypatch):
    monkeypatch.setattr(uagents, "Agent", OfflineAgent)
    monkeypatch.setenv("AGENT_ROLE", "concierge")
    monkeypatch.setenv("LOCAL_AGENT", "false")
    sys.modules.pop("agent", None)
    module = importlib.import_module("agent")
    yield module
    sys.modules.pop("agent", None)


def context():
    result = SimpleNamespace(storage=Memory(), session=uuid4(), sent=[])
    async def send_raw(destination, message_schema_digest, message_body, sync=False, timeout=30, *, protocol_digest=None):
        result.sent.append({"destination": destination, "message_schema_digest": message_schema_digest,
            "message_body": message_body, "protocol_digest": protocol_digest})
        return SimpleNamespace(status="delivered")
    result.send_raw = send_raw
    return result


def test_card_intents_are_bound_to_session_and_server_values(hosted):
    ctx = context()
    intent = hosted.issue_selection(ctx, "session-a", "cart", {"job_id": "real-job", "fingerprint": "real-quote"})
    forged = {**intent, "job_id": "forged-job", "fingerprint": "forged-quote"}
    decoded = hosted.decode_selection(ctx, "session-a", json.dumps(forged))
    assert decoded["job_id"] == "real-job"
    assert decoded["fingerprint"] == "real-quote"
    with pytest.raises(RoomPilotError):
        hosted.decode_selection(ctx, "session-b", json.dumps(intent))


def test_planner_prose_can_forward_an_existing_action_without_paid_parsing(hosted):
    ctx = context()
    value = hosted.issue_selection(ctx, "session-a", "preview", {"job_id": "job-1"})
    action = hosted.decode_selection(ctx, "session-a", "User approved preview. intent_token=" + value["intent_token"])
    assert action["action"] == "preview" and action["job_id"] == "job-1"


def test_planner_form_values_are_parsed_without_guessing_budget(hosted, monkeypatch):
    monkeypatch.setenv("ROOMPILOT_ACCESS_CODE", "private-demo-code")
    ctx = context()
    value = hosted.issue_selection(ctx, "session-a", "start", {})
    text = "User submitted style: Matte black; budget_usd: $2,450.50; appliance_set: oven,sink; access_code: private-demo-code; intent_token: " + value["intent_token"]
    action = hosted.decode_selection(ctx, "session-a", text)
    assert action["budget_usd"] == "2,450.50"
    assert action["style"] == "Matte black"
    assert action["appliance_set"] == "oven,sink"
    assert action["access_code"] == "private-demo-code"
    incomplete = hosted.decode_selection(ctx, "session-a", "Start " + value["intent_token"])
    assert "budget_usd" not in incomplete


def test_local_acp_replies_keep_chat_protocol_digest_after_specialist_result(hosted, monkeypatch):
    monkeypatch.setenv("LOCAL_AGENT", "true")
    ctx = context()
    asyncio.run(hosted.send_chat(ctx, "user-agent", "Your kitchen is ready."))
    assert ctx.sent[0]["protocol_digest"] == hosted.chat_protocol.digest
    assert "Your kitchen is ready." in ctx.sent[0]["message_body"]


def test_dispatch_records_correlated_work_and_uses_work_protocol(hosted, monkeypatch):
    monkeypatch.setenv("LOCAL_AGENT", "true")
    monkeypatch.setenv("ANALYST_ADDRESS", "agent1analyst")
    ctx = context()
    value = Job(id="job-1", owner="user")
    asyncio.run(hosted.dispatch(ctx, value, "analyst"))
    request = json.loads(ctx.sent[0]["message_body"])
    assert request["role"] == "analyst"
    assert ctx.storage.get("pending:job-1")["request_id"] == request["request_id"]
    assert ctx.sent[0]["protocol_digest"] == hosted.work_protocol.digest


class HostedLogger:
    def __init__(self):
        self.errors = []
    def error(self, message):
        self.errors.append(message)


def typed_context():
    ctx = SimpleNamespace(storage=Memory(), session=uuid4(), sent=[], logger=HostedLogger())
    async def send(destination, message):
        ctx.sent.append((destination, message))
        return SimpleNamespace(status="delivered")
    ctx.send = send
    return ctx


@pytest.mark.parametrize("kind", ["greeting", "specialist"])
def test_local_raw_passes_explicit_sync_and_timeout(hosted, monkeypatch, kind):
    from datetime import datetime, timezone
    from uagents_core.contrib.protocols.chat import ChatMessage, TextContent
    ctx = typed_context()
    monkeypatch.setenv("LOCAL_AGENT", "true")
    packets = []
    async def hosted_raw(destination, message_schema_digest, message_body, sync, timeout, protocol_digest=None):
        packets.append({"destination": destination, "body": json.loads(message_body),
            "sync": sync, "timeout": timeout, "protocol": protocol_digest})
        return SimpleNamespace(status="delivered")
    ctx.send_raw = hosted_raw
    if kind == "greeting":
        message = ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
            content=[TextContent(type="text", text="Hi")])
        asyncio.run(hosted.chat_received(ctx, "user-agent", message))
        assert "Welcome to RoomPilot" in packets[0]["body"]["content"][0]["text"]
        assert packets[0]["protocol"] == hosted.chat_protocol.digest
    else:
        monkeypatch.setenv("ANALYST_ADDRESS", "agent1analyst")
        asyncio.run(hosted.dispatch(ctx, Job(id="job-1", owner="user"), "analyst"))
        assert packets[0]["body"]["role"] == "analyst"
        assert packets[0]["protocol"] == hosted.work_protocol.digest
    assert len(packets) == 1 and ctx.logger.errors == []
    assert packets[0]["sync"] is False and packets[0]["timeout"] == 30


@pytest.mark.parametrize("kind", ["greeting", "specialist"])
def test_hosted_never_calls_unimplemented_raw_transport(hosted, monkeypatch, kind):
    from datetime import datetime, timezone
    from uagents_core.contrib.protocols.chat import ChatMessage, MetadataContent, TextContent
    ctx = typed_context()
    raw_calls = []
    async def unimplemented_raw(destination, message_schema_digest, message_body, sync, timeout, protocol_digest=None):
        raw_calls.append(destination)
        ctx.logger.error("The 'send_raw' method is not implemented in the hosted context")
        return None
    ctx.send_raw = unimplemented_raw
    if kind == "greeting":
        message = ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
            content=[TextContent(type="text", text="Hi")])
        asyncio.run(hosted.chat_received(ctx, "user-agent", message))
        content = [block for _, packet in ctx.sent for block in getattr(packet, "content", [])]
        assert any(isinstance(block, TextContent) and "Welcome to RoomPilot" in block.text for block in content)
        assert any(isinstance(block, MetadataContent) and block.metadata.get("card_kind") == "form" for block in content)
    else:
        monkeypatch.setenv("ANALYST_ADDRESS", "agent1analyst")
        asyncio.run(hosted.dispatch(ctx, Job(id="job-1", owner="user"), "analyst"))
        assert ctx.sent[0][0] == "agent1analyst" and ctx.sent[0][1].role == "analyst"
    assert raw_calls == [] and ctx.logger.errors == []


def test_hosted_greeting_without_raw_messaging(hosted):
    from datetime import datetime, timezone
    from uagents_core.contrib.protocols.chat import ChatMessage, MetadataContent, TextContent
    ctx = typed_context()
    message = ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
        content=[TextContent(type="text", text="Hi")])
    asyncio.run(hosted.chat_received(ctx, "user-agent", message))
    content = [block for _, packet in ctx.sent for block in getattr(packet, "content", [])]
    assert any(isinstance(block, TextContent) and "Welcome to RoomPilot" in block.text for block in content)
    assert any(isinstance(block, MetadataContent) and block.metadata.get("card_kind") == "form" for block in content)
    assert ctx.logger.errors == []


def test_hosted_legacy_raw_signature_is_not_called(hosted, monkeypatch):
    monkeypatch.setenv("ANALYST_ADDRESS", "agent1analyst")
    ctx = typed_context()
    async def legacy_raw(destination, message_schema_digest, message_body):
        pytest.fail("A raw sender without explicit protocol routing must not be called")
    ctx.send_raw = legacy_raw
    job = Job(id="job-1", owner="user")
    asyncio.run(hosted.dispatch(ctx, job, "analyst"))
    assert len(ctx.sent) == 1
    assert ctx.sent[0][0] == "agent1analyst"
    assert ctx.sent[0][1].role == "analyst"


def test_raw_send_failure_does_not_repeat_delivery(hosted, monkeypatch):
    monkeypatch.setenv("LOCAL_AGENT", "true")
    ctx = typed_context()
    attempts = []
    async def failing_raw(destination, message_schema_digest, message_body, sync=False, timeout=30, *, protocol_digest=None):
        attempts.append(destination)
        raise TypeError("transport failed after delivery")
    ctx.send_raw = failing_raw
    with pytest.raises(TypeError):
        asyncio.run(hosted.send_chat(ctx, "user-agent", "Your saved design"))
    assert attempts == ["user-agent"]
    assert ctx.sent == []


def test_conversation_failure_uses_hosted_logger_and_sends_a_reply(hosted, monkeypatch):
    from datetime import datetime, timezone
    from uagents_core.contrib.protocols.chat import ChatMessage, TextContent
    ctx = typed_context()
    def broken_intake(selection):
        raise ValueError("private-user-data-and-key")
    monkeypatch.setattr(hosted, "intake_card", broken_intake)
    message = ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
        content=[TextContent(type="text", text="Hi")])
    asyncio.run(hosted.chat_received(ctx, "user-agent", message))
    assert len(ctx.logger.errors) == 1
    assert "Conversation failed: ValueError" in ctx.logger.errors[0]
    assert "broken_intake" in ctx.logger.errors[0]
    assert "private-user-data-and-key" not in ctx.logger.errors[0]
    assert any("This step could not finish" in block.text for _, packet in ctx.sent
        for block in getattr(packet, "content", []) if isinstance(block, TextContent))


def test_specialist_failure_uses_hosted_logger_and_returns_saved_job(hosted, monkeypatch):
    monkeypatch.setattr(hosted, "ROLE", "budget")
    monkeypatch.setenv("CONCIERGE_ADDRESS", "agent1concierge")
    async def failing_specialist(*args, **kwargs):
        raise RuntimeError("private-provider-secret")
    monkeypatch.setattr(hosted, "run_specialist", failing_specialist)
    ctx = typed_context()
    job = Job(id="job-1", owner="user")
    request = hosted.WorkRequest(job_id=job.id, role="budget", request_id="req-1", job_json=job.model_dump_json())
    asyncio.run(hosted.work_received(ctx, "agent1concierge", request))
    assert len(ctx.logger.errors) == 1
    assert "Specialist failed: RuntimeError" in ctx.logger.errors[0]
    assert "private-provider-secret" not in ctx.logger.errors[0]
    recipient, response = ctx.sent[0]
    assert recipient == "agent1concierge" and not response.ok
    assert json.loads(response.error_json)["code"] == "unexpected_error"
    assert ctx.storage.get("result:req-1")["done"] is True


def test_product_research_can_start_before_cart_is_configured(hosted, monkeypatch):
    from roompilot_models import Brief
    for role in hosted.WORKFLOW:
        monkeypatch.setenv(role.upper() + "_ADDRESS", "agent1" + role)
    for role in ("cart", "recovery"):
        monkeypatch.delenv(role.upper() + "_ADDRESS", raising=False)
    ctx = typed_context()
    state = {"brief": Brief().model_dump(), "image_ref": {"url": "https://example.com/kitchen.jpg"}}
    asyncio.run(hosted.start_design(ctx, "buyer", "session-1", state))
    assert state.get("job_id")
    requests = [message for _, message in ctx.sent if isinstance(message, hosted.WorkRequest)]
    assert len(requests) == 1 and requests[0].role == "analyst"


def test_product_research_requires_its_first_specialist(hosted, monkeypatch):
    from roompilot_models import Brief
    monkeypatch.delenv("ANALYST_ADDRESS", raising=False)
    ctx = typed_context()
    state = {"brief": Brief().model_dump(), "image_ref": {"url": "https://example.com/kitchen.jpg"}}
    with pytest.raises(RoomPilotError) as failure:
        asyncio.run(hosted.start_design(ctx, "buyer", "session-1", state))
    assert failure.value.code == "missing_agents" and "analyst" in failure.value.message
    assert not ctx.sent


def test_private_photo_is_relayed_only_to_analyst_without_storage_key(hosted, monkeypatch):
    import base64
    from unittest.mock import AsyncMock
    monkeypatch.setenv("ANALYST_ADDRESS", "agent1analyst")
    monkeypatch.delenv("AGENTVERSE_API_KEY", raising=False)
    photo = b"private-photo-bytes"
    monkeypatch.setattr(hosted, "host_load_image", AsyncMock(return_value=(photo, "image/jpeg")))
    ctx = typed_context()
    value = Job(id="private-job", owner="buyer", image_ref={"asset_id": str(uuid4())})
    asyncio.run(hosted.dispatch(ctx, value, "analyst"))
    request = ctx.sent[0][1]
    options = json.loads(request.options_json)
    assert base64.b64decode(options["photo_data"]) == photo
    assert "photo_data" not in request.job_json
    assert hosted.host_load_image.await_count == 1
    monkeypatch.setenv("STYLIST_ADDRESS", "agent1stylist")
    asyncio.run(hosted.dispatch(ctx, value, "stylist"))
    assert "photo_data" not in json.loads(ctx.sent[-1][1].options_json)


def test_private_photo_relay_rejects_oversized_payload_before_send(hosted, monkeypatch):
    from unittest.mock import AsyncMock
    monkeypatch.setenv("ANALYST_ADDRESS", "agent1analyst")
    monkeypatch.setattr(hosted, "host_load_image", AsyncMock(return_value=(b"x" * (512 * 1024 + 1), "image/jpeg")))
    ctx = typed_context()
    value = Job(id="large-job", owner="buyer", image_ref={"asset_id": str(uuid4())})
    with pytest.raises(RoomPilotError) as failure:
        asyncio.run(hosted.dispatch(ctx, value, "analyst"))
    assert failure.value.code == "photo_too_large"
    assert not ctx.sent


def test_review_card_offers_cart_without_generated_preview(hosted):
    from roompilot_cards import review_card
    job = Job(id="card-job", owner="buyer")
    metadata = review_card(job, lambda action, payload: {"action": action, **payload})
    payload = json.loads(metadata["card_payload"])
    assert payload["approve_cta"]["selection"]["action"] == "cart"
    assert "preview" not in payload["approve_cta"]["label"].lower()


def test_concierge_recovers_without_a_separate_recovery_agent(hosted, monkeypatch):
    monkeypatch.setenv("RECOVERY_ADDRESS", "")
    from uagents_core.contrib.protocols.chat import MetadataContent
    ctx = typed_context()
    job = Job(id="job-1", owner="buyer")
    job.room = {"saved_analysis": True}
    ctx.storage.set("job_session:" + job.id, "session-1")
    ctx.storage.set("pending:" + job.id, {"role": "scout"})
    asyncio.run(hosted.handle_failure(ctx, job, "scout", RoomPilotError("provider_timeout", "The search timed out.", True)))
    assert ctx.storage.get("pending:" + job.id) is None
    assert hosted.read_job(ctx, job.id).room == {"saved_analysis": True}
    content = [block for _, message in ctx.sent for block in getattr(message, "content", [])]
    metadata = next(block.metadata for block in content if isinstance(block, MetadataContent))
    selection = json.loads(metadata["card_payload"])["ctas"][0]["selection"]
    action = hosted.decode_selection(ctx, "session-1", json.dumps(selection))
    assert action["action"] == "retry" and action["job_id"] == job.id
    assert not any(isinstance(message, hosted.WorkRequest) for _, message in ctx.sent)
