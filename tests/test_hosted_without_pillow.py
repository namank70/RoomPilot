import io
import os
from pathlib import Path
import subprocess
import sys

import pytest
from PIL import Image

import roompilot_core as core
from roompilot_models import RoomPilotError


@pytest.mark.parametrize("format,mime", [("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp")])
def test_hosted_images_work_without_pillow(monkeypatch, format, mime):
    buffer = io.BytesIO()
    Image.new("RGB", (120, 80), "white").save(buffer, format=format)
    data = buffer.getvalue()
    monkeypatch.setattr(core, "Image", None)
    monkeypatch.setattr(core, "ImageOps", None)
    result, detected = core.normalize_image(data)
    assert result == data and detected == mime
    assert core.image_header(data)[1:] == (120, 80)


def test_no_pillow_rejects_invalid_or_unbounded_images(monkeypatch):
    monkeypatch.setattr(core, "Image", None)
    for data in [b"not an image", b"\x89PNG\r\n\x1a\n", b"x" * (4 * 1024 * 1024 + 1)]:
        with pytest.raises(RoomPilotError):
            core.normalize_image(data)


def test_concierge_imports_and_answers_hi_in_a_fresh_process_without_pillow():
    script = r'''
import asyncio, builtins, json
from datetime import datetime, timezone
from types import SimpleNamespace, ModuleType
from uuid import uuid4
original_import = builtins.__import__
hosted_modules = {}
def blocked_import(name, *args, **kwargs):
    if name == "PIL" or name.startswith("PIL."):
        raise ModuleNotFoundError("No module named 'PIL'")
    if name == "roompilot_core":
        if name not in hosted_modules:
            from pathlib import Path
            module = ModuleType(name)
            # Simulate a hosted helper module absent from sys.modules.
            exec(compile(Path(name + ".py").read_text(encoding="utf-8"), name + ".py", "exec"), module.__dict__)
            hosted_modules[name] = module
        return hosted_modules[name]
    return original_import(name, *args, **kwargs)
builtins.__import__ = blocked_import
import uagents
class OfflineAgent:
    def __init__(self, *args, **kwargs): pass
    def include(self, *args, **kwargs): pass
uagents.Agent = OfflineAgent
import agent
from uagents_core.contrib.protocols.chat import ChatMessage, TextContent
class Storage:
    def __init__(self): self.data = {}
    def get(self, key): return self.data.get(key)
    def set(self, key, value): self.data[key] = value
sent = []
async def send(destination, message):
    if isinstance(message, ChatMessage):
        sent.append(json.loads(message.model_dump_json()))
async def send_raw(destination, message_schema_digest, message_body, sync, timeout, *, protocol_digest=None):
    raise AssertionError("HostedContext.send_raw is an unimplemented stub")
ctx = SimpleNamespace(storage=Storage(), session=uuid4(), send=send, send_raw=send_raw)
message = ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=[TextContent(type="text", text="Hi")])
asyncio.run(agent.chat_received(ctx, "buyer-agent", message))
assert any("Welcome to RoomPilot" in block.get("text", "") for packet in sent for block in packet["content"])
assert any(block.get("metadata", {}).get("card_kind") == "form" for packet in sent for block in packet["content"])
print("Hosted Concierge greeting works without Pillow.")
'''
    environment = {**os.environ, "AGENT_ROLE": "concierge", "LOCAL_AGENT": "false", "ENABLE_PAID_CALLS": "false", "ENABLE_PAYMENT_DEMO": "false"}
    result = subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).resolve().parent.parent,
        env=environment, capture_output=True, text=True, timeout=45)
    assert result.returncode == 0, result.stderr


def test_configuration_loads_in_an_unregistered_helper_module():
    path = Path(__file__).resolve().parent.parent / "roompilot_core.py"
    namespace = {"__name__": "_unregistered_agentverse_helper_"}
    exec(compile(path.read_text(encoding="utf-8"), "roompilot_core.py", "exec"), namespace)
    settings = namespace["Settings"](enabled=True, max_jobs=2)
    assert settings.enabled is True and settings.max_jobs == 2
    assert settings.max_products == 6
