"""Deploy this file and the four roompilot_*.py helpers to EACH hosted agent.

Set AGENT_ROLE to that project's role. Only the concierge implements public ACP;
specialists accept signed work exclusively from CONCIERGE_ADDRESS.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import inspect
import json
import os
import re
import secrets
import time
from datetime import datetime, timezone
from uuid import UUID, uuid4

from uagents import Agent, Context, Model, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement, ChatMessage, MetadataContent, Resource, ResourceContent,
    StartSessionContent, TextContent, chat_protocol_spec,
)
from uagents_core.storage import ExternalStorage

from roompilot_cards import intake_card, cart_card, products_card, review_card, summary_text
from roompilot_core import Settings, authorize, normalize_image, recover, run_specialist, safe_download, select_products
from roompilot_models import Brief, Job, ROLES, STYLES, RoomPilotError, money_to_cents
from roompilot_payments import build_payment_protocol, prepare_payment

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROLE = os.getenv("AGENT_ROLE", "concierge").lower()
if ROLE not in ROLES:
    raise ValueError("AGENT_ROLE must be one of: " + ", ".join(ROLES))

if os.getenv("LOCAL_AGENT", "false").lower() == "true":
    if not os.getenv("AGENT_SEED"):
        raise ValueError("Set a unique AGENT_SEED for the local agent.")
    agent = Agent(name="RoomPilot " + ROLE, seed=os.environ["AGENT_SEED"],
        port=int(os.getenv("AGENT_PORT", "8010")), mailbox=True)
else:
    agent = Agent()

WORKFLOW = ("analyst", "stylist", "scout", "budget", "reviewer", "visualizer")
work_protocol = Protocol(name="RoomPilot specialist workflow", version="1.0.0")
chat_protocol = Protocol(spec=chat_protocol_spec)


class WorkRequest(Model):
    job_id: str
    role: str
    request_id: str
    job_json: str
    options_json: str = "{}"


class WorkResult(Model):
    job_id: str
    role: str
    request_id: str
    job_json: str
    ok: bool
    error_json: str = "{}"


def address(role: str) -> str:
    return os.getenv(role.upper() + "_ADDRESS", "")


def session_key(ctx, sender):
    return "session:" + hashlib.sha256((sender + ":" + str(ctx.session)).encode()).hexdigest()


def save_job(ctx, job):
    ctx.storage.set("job:" + job.id, job.model_dump())


def read_job(ctx, job_id):
    raw = ctx.storage.get("job:" + job_id)
    if not raw:
        raise RoomPilotError("missing_job", "This design session expired. Start with a kitchen photo again.")
    return Job.model_validate(raw)


async def send_chat(ctx, recipient, text, metadata=None, resources=None):
    content = [TextContent(type="text", text=text)] if text else []
    if metadata:
        content.append(MetadataContent(type="metadata", metadata=metadata))
    for asset in resources or []:
        content.append(ResourceContent(type="resource", resource_id=UUID(asset["asset_id"]),
            resource=Resource(uri=asset["uri"], metadata={"mime_type": asset.get("mime_type", "image/jpeg"), "role": "generated-image"})))
    message = ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=content)
    # Local SDK messages need explicit ACP routing after specialist responses;
    # hosted contexts use their supported typed-message transport instead.
    return await send_protocol_message(ctx, recipient, message, chat_protocol)


async def send_protocol_message(ctx, recipient, message, protocol):
    """Use hosted typed messaging; explicit protocol routing is local-only.

    HostedContext exposes send_raw as an unimplemented stub. Its presence and
    signature cannot establish support. Choose transport before any delivery.
    """
    if os.getenv("LOCAL_AGENT", "false").lower() != "true":
        return await ctx.send(recipient, message)
    raw_send = getattr(ctx, "send_raw", None)
    parameters = {}
    if callable(raw_send):
        try:
            parameters = inspect.signature(raw_send).parameters
        except (TypeError, ValueError):
            pass
    keywords = {"destination", "message_schema_digest", "message_body", "protocol_digest", "sync", "timeout"}
    if keywords.issubset(parameters) and all(
        parameters[name].kind != inspect.Parameter.POSITIONAL_ONLY for name in keywords
    ):
        return await raw_send(destination=recipient, message_schema_digest=Model.build_schema_digest(message),
            message_body=message.model_dump_json(), protocol_digest=protocol.digest, sync=False, timeout=30)
    return await ctx.send(recipient, message)


def log_failure(ctx, label, error):
    # Hosted StorageLogger accepts one string. Do not log exception values,
    # message bodies, or local variables, which may contain user data or keys.
    locations = []
    trace = error.__traceback__
    while trace:
        code = trace.tb_frame.f_code
        filename = code.co_filename.replace("\\", "/").rsplit("/", 1)[-1]
        locations.append(f"{filename}:{trace.tb_lineno} ({code.co_name})")
        trace = trace.tb_next
    ctx.logger.error(f"{label}: {type(error).__name__}; location: " + " -> ".join(locations[-4:]))


def issue_selection(ctx, session: str, action: str, payload: dict):
    token = "rp_" + secrets.token_hex(16)
    ctx.storage.set("intent:" + token, {"session": session, "action": action, "payload": payload, "expires": time.time() + 3600})
    return {"action": action, "intent_token": token, **payload}


def decode_selection(ctx, session: str, text: str):
    """Handle both direct JSON and planner prose without a paid intent model."""
    payload = {}
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            payload = value
    except ValueError:
        # Planner forwarding preserves opaque selection identifiers.
        pass
    token = payload.get("intent_token")
    if not token:
        match = re.search(r"\brp_[0-9a-f]{32}\b", text)
        token = match.group(0) if match else None
    if not token:
        return None
    intent = ctx.storage.get("intent:" + token)
    if not intent or intent["session"] != session or intent["expires"] < time.time():
        raise RoomPilotError("expired_action", "That action expired. Ask to review your current design again.")
    # Recover named form values from planner prose without sending a demo secret
    # to an LLM. An unrecognized budget is rejected rather than silently guessed.
    if intent["action"] == "start" and not payload:
        configured_code = Settings.from_env().access_code
        if configured_code and configured_code in text:
            payload["access_code"] = configured_code
        for style in STYLES:
            if style.lower() in text.lower():
                payload["style"] = style
                break
        budget = re.search(r'(?:budget_usd|budget)\s*["\x27]?\s*(?:[:=]|of|is)?\s*["\x27$ ]*([0-9][0-9,]*(?:\.[0-9]{1,2})?)', text, re.I)
        if budget:
            payload["budget_usd"] = budget.group(1)
        appliance_set = re.search(r'appliance_set\s*["\x27]?\s*[:=]\s*["\x27 ]*((?:oven|microwave|sink)(?:\s*,\s*(?:oven|microwave|sink))*)', text, re.I)
        if appliance_set:
            payload["appliance_set"] = appliance_set.group(1).lower().replace(" ", "")
    # Static values come from server-side intent storage, not mutable client fields.
    return {**payload, **intent["payload"], "action": intent["action"]}


def attachment_ref(item):
    resources = item.resource if isinstance(item.resource, list) else [item.resource]
    for resource in resources:
        candidates = [resource.uri] + [resource.metadata.get(k) for k in ("url", "uri", "source", "image_url")]
        for candidate in candidates:
            if isinstance(candidate, str) and candidate.startswith("https://"):
                return {"url": candidate}
        if resource.uri.startswith("agent-storage://"):
            return {"asset_id": str(item.resource_id)}
    return None


async def host_load_image(ctx, ref):
    if ref.get("inline_data"):
        return normalize_image(base64.b64decode(ref["inline_data"], validate=True))
    if ref.get("url"):
        data, _, _ = await safe_download(ref["url"])
        return normalize_image(data)
    if ref.get("asset_id"):
        settings = Settings.from_env()
        # Input attachments are read as this signed agent; new shared assets use
        # the account storage token. Never forward that token in a work message.
        if ref.get("shared") and settings.storage_key:
            storage = ExternalStorage(api_token=settings.storage_key, storage_url=settings.agentverse_url + "/v1/storage")
        else:
            storage = ExternalStorage(identity=ctx.agent.identity, storage_url=settings.agentverse_url + "/v1/storage")
        try:
            result = await asyncio.to_thread(storage.download, ref["asset_id"])
            contents = result["contents"]
            if isinstance(contents, str):
                contents = base64.b64decode(contents, validate=True)
            return normalize_image(contents)
        except Exception:
            raise RoomPilotError("attachment_unavailable", "The kitchen attachment could not be opened. Use Chat with Agent and upload the photo again.", True) from None
    raise RoomPilotError("missing_photo", "Attach a kitchen photo to begin.")


async def dispatch(ctx, job, role, options=None):
    target = address(role)
    if not target:
        raise RoomPilotError("agent_address_required", "The " + role + " agent address has not been configured yet.")
    options = dict(options or {})
    if role == "analyst" and job.image_ref.get("asset_id") and not job.image_ref.get("shared"):
        data, mime = await host_load_image(ctx, job.image_ref)
        if len(data) > 512 * 1024:
            raise RoomPilotError("photo_too_large", "For this demo, upload a kitchen photo smaller than 512 KB so it can be sent privately to the room analyst.")
        options["photo_data"] = base64.b64encode(data).decode()
        options["photo_mime"] = mime
    request_id = uuid4().hex
    job.status = "running:" + role
    job.record("concierge", "Sent work to the " + role + " agent.")
    save_job(ctx, job)
    ctx.storage.set("pending:" + job.id, {"role": role, "request_id": request_id, "started": time.time(), "options": options or {}})
    message = WorkRequest(job_id=job.id, role=role, request_id=request_id,
        job_json=job.model_dump_json(), options_json=json.dumps(options or {}))
    result = await send_protocol_message(ctx, target, message, work_protocol)
    # ctx.send returns MsgStatus, not a confirmation that the work finished.
    status = str(getattr(result, "status", "")).lower()
    if "fail" in status:
        raise RoomPilotError("agent_unreachable", "The " + role + " agent could not be reached. Check that it is running.", True)


async def handle_failure(ctx, job, failed_role, error):
    if failed_role != "recovery" and address("recovery"):
        try:
            await dispatch(ctx, job, "recovery", {"failed_role": failed_role, "error": {"code": error.code, "message": error.message, "retryable": error.retryable}})
            return
        except RoomPilotError:
            pass
    recover(job, failed_role, error)
    save_job(ctx, job)
    ctx.storage.set("pending:" + job.id, None)
    await show_recovery(ctx, job)


async def show_recovery(ctx, job):
    from roompilot_cards import card
    failure = job.errors[-1]
    session = ctx.storage.get("job_session:" + job.id) or session_key(ctx, job.owner)
    metadata = None
    if failure["role"] in WORKFLOW and failure.get("retryable") and failure["code"] != "usage_limit":
        metadata = card("detail", {"title": "Your progress is saved", "summary_rows": [
            {"label": "Step", "value": failure["role"]}, {"label": "What happened", "value": failure["message"]}],
            "ctas": [{"label": "Retry this step within usage limits", "primary": True,
                "selection": issue_selection(ctx, session, "retry", {"job_id": job.id})}]})
    await send_chat(ctx, job.owner, "Your progress is saved. " + failure["message"] + " Automatic retries are disabled for potentially billable requests.", metadata)


async def show_products(ctx, job, session):
    def selection(action, payload):
        return issue_selection(ctx, session, action, {"job_id": job.id, **payload})
    await send_chat(ctx, job.owner, "Here are products sourced for your kitchen. These are retailer product photos; your original room photo is unchanged.", products_card(job, selection))
    text = summary_text(job)
    text += "\n\nAll retailer links:\n" + "\n".join("- [" + p.title + "](" + p.source_url + ")" for p in job.products)
    await send_chat(ctx, job.owner, text, review_card(job, selection) if job.review.get("can_cart", job.review.get("can_preview")) else None)


def payment_job_for_session(ctx, sender):
    skey = session_key(ctx, sender)
    state = ctx.storage.get(skey) or {}
    if not state.get("authorized") or not state.get("job_id"):
        raise RoomPilotError("payment_session", "Start an authorized RoomPilot conversation first.")
    job = read_job(ctx, state["job_id"])
    if job.owner != sender or ctx.storage.get("job_session:" + job.id) != skey:
        raise RoomPilotError("payment_session", "This payment does not belong to the current conversation.")
    return job


payment_protocol = build_payment_protocol(payment_job_for_session, save_job, send_chat)


async def offer_payment_demo(ctx, job, session):
    settings = Settings.from_env()
    if not settings.payment_demo_enabled or job.payment_demo.get("verified"):
        return
    if (not settings.stripe_test_secret.startswith("sk_test_")
        or not settings.stripe_test_publishable.startswith("pk_test_")
        or not 50 <= settings.service_fee_cents <= 500):
        # An optional feature must not turn a completed primary cart into failure.
        return
    from roompilot_cards import card
    from decimal import Decimal
    await send_chat(ctx, job.owner, "Optional monetization demo: a test-only fee for RoomPilot's design service. Your appliance cart is already complete and remains free to review.", card("review", {
        "title": "Optional design-service payment demo", "summary_rows": [
            {"label": "Service", "value": "RoomPilot kitchen design service"},
            {"label": "TEST fee", "value": f"${Decimal(settings.service_fee_cents) / 100:.2f}"},
            {"label": "Mode", "value": "Stripe test only; no appliance purchase"}],
        "approve_cta": {"label": "Try optional TEST payment", "primary": True,
            "selection": issue_selection(ctx, session, "service_payment", {"job_id": job.id, "fingerprint": job.fingerprint()})},
        "reject_cta": {"label": "Keep my cart without payment", "selection": issue_selection(ctx, session, "browse", {"job_id": job.id})}}))


@work_protocol.on_message(WorkRequest, replies={WorkResult})
async def work_received(ctx: Context, sender: str, message: WorkRequest):
    if ROLE == "concierge" or sender != address("concierge") or message.role != ROLE:
        return
    cache_key = "result:" + message.request_id
    cached = ctx.storage.get(cache_key)
    if cached and cached.get("done"):
        await ctx.send(sender, WorkResult.parse_obj(cached["result"]))
        return
    if cached:
        # Unknown outcome: do not replay a potentially billable request.
        await ctx.send(sender, WorkResult(job_id=message.job_id, role=ROLE, request_id=message.request_id, job_json=message.job_json, ok=False,
            error_json=json.dumps({"code": "uncertain_outcome", "message": "This request was already started. Review saved results before retrying.", "retryable": False})))
        return
    ctx.storage.set(cache_key, {"done": False})
    job = Job.model_validate_json(message.job_json)
    if job.id != message.job_id:
        return
    previous = ctx.storage.get("job:" + job.id)
    if previous:
        # A lost reply must not erase quota already reserved by this specialist.
        for key, consumed in previous.get("usage", {}).items():
            job.usage[key] = max(job.usage.get(key, 0), int(consumed))
    error = None
    try:
        options = json.loads(message.options_json)
        async def load_work_image(ref):
            if options.get("photo_data"):
                return normalize_image(base64.b64decode(options["photo_data"], validate=True))
            return await host_load_image(ctx, ref)
        await run_specialist(ROLE, job, Settings.from_env(), lambda current: save_job(ctx, current),
            load_work_image, None, options=options)
    except RoomPilotError as exc:
        error = {"code": exc.code, "message": exc.message, "retryable": exc.retryable}
    except Exception as exc:
        log_failure(ctx, "Specialist failed", exc)
        error = {"code": "unexpected_error", "message": "The specialist could not finish. Your progress is saved.", "retryable": True}
    response = WorkResult(job_id=job.id, role=ROLE, request_id=message.request_id, job_json=job.model_dump_json(), ok=error is None,
        error_json=json.dumps(error or {}))
    ctx.storage.set(cache_key, {"done": True, "result": response.dict()})
    await ctx.send(sender, response)


@work_protocol.on_message(WorkResult, replies={WorkRequest, ChatMessage})
async def work_finished(ctx: Context, sender: str, message: WorkResult):
    if ROLE != "concierge" or sender != address(message.role):
        return
    pending = ctx.storage.get("pending:" + message.job_id)
    if not pending or pending["request_id"] != message.request_id or pending["role"] != message.role:
        return
    job = Job.model_validate_json(message.job_json)
    original = read_job(ctx, message.job_id)
    if job.id != original.id or job.owner != original.owner:
        return
    save_job(ctx, job)
    ctx.storage.set("pending:" + job.id, None)
    session = ctx.storage.get("job_session:" + job.id)
    if not message.ok:
        detail = json.loads(message.error_json)
        await handle_failure(ctx, job, message.role, RoomPilotError(detail.get("code", "failed"), detail.get("message", "Step failed."), detail.get("retryable", False)))
        return
    try:
        if message.role in WORKFLOW and message.role != "visualizer":
            await dispatch(ctx, job, WORKFLOW[WORKFLOW.index(message.role) + 1])
        elif message.role == "visualizer":
            await show_products(ctx, job, session)
        elif message.role == "cart":
            def selection(action, payload):
                return issue_selection(ctx, session, action, {"job_id": job.id, **payload})
            await send_chat(ctx, job.owner, "Your appliance cart is saved inside RoomPilot. No payment or retailer order was placed.\n\n" + summary_text(job), cart_card(job, selection))
            await offer_payment_demo(ctx, job, session)
        elif message.role == "recovery":
            await show_recovery(ctx, job)
    except RoomPilotError as error:
        await handle_failure(ctx, job, message.role, error)


@chat_protocol.on_message(ChatMessage)
async def chat_received(ctx: Context, sender: str, message: ChatMessage):
    if ROLE != "concierge":
        return
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=message.msg_id))
    skey = session_key(ctx, sender)
    state = ctx.storage.get(skey) or {}
    duplicate = "chat_seen:" + str(message.msg_id)
    if ctx.storage.get(duplicate):
        return
    ctx.storage.set(duplicate, True)
    text = "\n".join(item.text for item in message.content if isinstance(item, TextContent)).strip()
    for item in message.content:
        if isinstance(item, StartSessionContent):
            await send_chat(ctx, sender, "", {"attachments": "true"})
        if isinstance(item, ResourceContent):
            ref = attachment_ref(item)
            if ref:
                state["image_ref"] = ref
    ctx.storage.set(skey, state)
    try:
        action = decode_selection(ctx, skey, text)
        if action and action["action"] == "start":
            authorize(str(action.get("access_code", "")), Settings.from_env())
            if "budget_usd" not in action or "style" not in action:
                raise RoomPilotError("form_values_required", "The style or budget was not forwarded. Use a direct @mention or Chat with Agent and submit the design form again.")
            state["authorized"] = True
            try:
                brief = Brief(style=str(action.get("style", "Warm minimal")), budget_cents=money_to_cents(action.get("budget_usd", "3000")),
                    notes=str(action.get("notes") or "Preserve the kitchen layout and cabinets."),
                    categories=[c.strip() for c in str(action.get("appliance_set", "oven,microwave,sink")).split(",") if c.strip()])
            except ValueError:
                raise RoomPilotError("invalid_brief", "Choose a style and a total appliance budget between $100 and $100,000.") from None
            state["brief"] = brief.model_dump()
            ctx.storage.set(skey, state)
            if not state.get("image_ref"):
                await send_chat(ctx, sender, "Your brief is saved. Attach a kitchen photo to start the design team.")
                return
            await start_design(ctx, sender, skey, state)
            return
        if state.get("authorized") and state.get("brief") and state.get("image_ref") and not state.get("job_id") and not action:
            await start_design(ctx, sender, skey, state)
            return
        if action:
            if not state.get("authorized"):
                raise RoomPilotError("access_denied", "Start with your demo access code.")
            job = read_job(ctx, action.get("job_id", ""))
            if job.owner != sender or ctx.storage.get("job_session:" + job.id) != skey:
                raise RoomPilotError("access_denied", "This design belongs to another session.")
            pending = ctx.storage.get("pending:" + job.id)
            if pending:
                if time.time() - pending["started"] > 240:
                    ctx.storage.set("pending:" + job.id, None)
                    recover(job, pending["role"], RoomPilotError("agent_timeout", "The specialist has not replied. Confirm its status before retrying a billable step.", True))
                    save_job(ctx, job)
                else:
                    await send_chat(ctx, sender, "The " + pending["role"] + " agent is still working. Your request has not been repeated.")
                    return
            kind = action["action"]
            if kind == "select":
                product = next((p for p in job.products if p.id == action.get("product_id")), None)
                if not product:
                    raise RoomPilotError("invalid_selection", "That product is no longer in this design.")
                ids = [p.id for p in job.chosen() if p.category != product.category] + [product.id]
                select_products(job, ids)
                save_job(ctx, job)
                await dispatch(ctx, job, "budget")
            elif kind == "preview":
                await show_products(ctx, job, skey)
            elif kind == "cart":
                await dispatch(ctx, job, "cart", {"fingerprint": action.get("fingerprint", ""), "confirmed": True})
            elif kind == "service_payment":
                if action.get("fingerprint") != job.fingerprint():
                    raise RoomPilotError("stale_selection", "Review the current design before trying its service-payment demo.")
                request = await prepare_payment(job, Settings.from_env(), sender=sender, seller=ctx.agent.address,
                    chat_session=str(ctx.session), save=lambda current: save_job(ctx, current))
                await send_protocol_message(ctx, sender, request, payment_protocol)
            elif kind == "retry":
                if not job.errors or job.errors[-1]["role"] not in WORKFLOW:
                    raise RoomPilotError("explicit_action_required", "Use the dedicated preview or cart action for that step.")
                await dispatch(ctx, job, job.errors[-1]["role"])
            elif kind == "browse":
                await show_products(ctx, job, skey)
            return
        if state.get("job_id") and text.lower() in {"review", "status", "products", "preview", "cart"}:
            job = read_job(ctx, state["job_id"])
            if job.cart and text.lower() == "cart":
                def selection(action, payload):
                    return issue_selection(ctx, skey, action, {"job_id": job.id, **payload})
                await send_chat(ctx, sender, "Your saved appliance cart.\n\n" + summary_text(job), cart_card(job, selection))
                await offer_payment_demo(ctx, job, skey)
            elif job.products:
                await show_products(ctx, job, skey)
            else:
                await send_chat(ctx, sender, "Design status: " + job.status + ". Your progress is saved.")
            return
        await send_chat(ctx, sender, "Welcome to RoomPilot. Attach a kitchen photo under 512 KB, then choose your appliance style and budget. We'll find real products, show their retailer photos and links, and save your appliance cart. No real money or retailer orders.",
            intake_card(issue_selection(ctx, skey, "start", {})))
    except RoomPilotError as error:
        await send_chat(ctx, sender, error.message)
    except Exception as error:
        log_failure(ctx, "Conversation failed", error)
        await send_chat(ctx, sender, "This step could not finish. Your saved design is available. Check agent addresses and service configuration.")


async def start_design(ctx, sender, skey, state):
    settings = Settings.from_env()
    # The existing visualizer slot now checks retailer photos without a model.
    missing = [role for role in WORKFLOW if not address(role)]
    if missing:
        raise RoomPilotError("missing_agents", "Configure these specialist addresses first: " + ", ".join(missing))
    day_key = "daily_jobs:" + datetime.now(timezone.utc).date().isoformat()
    count = int(ctx.storage.get(day_key) or 0)
    if count >= settings.max_jobs:
        raise RoomPilotError("daily_limit", "Today's demo design limit has been reached. Existing designs remain available.")
    ctx.storage.set(day_key, count + 1)
    job = Job(id=uuid4().hex, owner=sender, brief=Brief.model_validate(state["brief"]), image_ref=state["image_ref"])
    job.record("concierge", "Saved the kitchen photo and appliance brief.")
    state["job_id"] = job.id
    ctx.storage.set(skey, state)
    ctx.storage.set("job_session:" + job.id, skey)
    save_job(ctx, job)
    await send_chat(ctx, sender, "Your team is analyzing the room, sourcing products, checking the budget and fit notes, and checking retailer photos. Approve the selection before saving your cart.")
    await dispatch(ctx, job, "analyst")


@chat_protocol.on_message(ChatAcknowledgement)
async def acknowledgement(ctx: Context, sender: str, message: ChatAcknowledgement):
    pass


agent.include(work_protocol, publish_manifest=False)
if ROLE == "concierge":
    agent.include(chat_protocol, publish_manifest=True)
    if Settings.from_env().payment_demo_enabled:
        agent.include(payment_protocol, publish_manifest=True)

if __name__ == "__main__" and os.getenv("LOCAL_AGENT", "false").lower() == "true":
    agent.run()
