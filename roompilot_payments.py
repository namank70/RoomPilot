"""Optional Agent Payment Protocol demo for a RoomPilot SERVICE fee.

The primary kitchen workflow always ends at a free planning cart. This module
cannot accept live Stripe keys and never purchases appliances. Enable only after
checking that the judging client supports embedded Payment Protocol checkout.
"""
from __future__ import annotations

import hashlib
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

import httpx
from uagents import Model, Protocol
from uagents_core.contrib.protocols.payment import (
    CancelPayment, CommitPayment, CompletePayment, Funds, RejectPayment,
    RequestPayment, payment_protocol_spec,
)

from roompilot_core import Settings, validate_public_url
from roompilot_models import Job, RoomPilotError, utcnow


def check_payment_config(settings: Settings):
    if not settings.payment_demo_enabled:
        raise RoomPilotError("payment_demo_disabled", "The optional service-payment demo is disabled. Your kitchen cart is available without it.")
    if not settings.stripe_test_secret.startswith("sk_test_") or not settings.stripe_test_publishable.startswith("pk_test_"):
        raise RoomPilotError("test_keys_required", "The optional demo requires Stripe test secret and publishable keys. Live keys are rejected.")
    if not 50 <= settings.service_fee_cents <= 500:
        raise RoomPilotError("invalid_service_fee", "Keep the test service fee between $0.50 and $5.00.")
    validate_public_url(settings.payment_return_url, resolve=False)


def validate_service_job(job: Job, sender: str):
    if job.owner != sender:
        raise RoomPilotError("payment_owner", "That design belongs to another conversation.")
    if not job.cart.get("id") or job.cart.get("fingerprint") != job.fingerprint():
        raise RoomPilotError("payment_design_changed", "Finish the current appliance cart before trying the optional service-payment demo.")


async def stripe_api(method: str, path: str, settings: Settings, *, data=None, idempotency=None):
    check_payment_config(settings)
    headers = {"Authorization": "Bearer " + settings.stripe_test_secret}
    if idempotency:
        headers["Idempotency-Key"] = idempotency
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.request(method, "https://api.stripe.com/v1/" + path, data=data, headers=headers)
            if response.status_code >= 400:
                raise RoomPilotError("stripe_test_error", f"The optional Stripe test request failed (HTTP {response.status_code}). Your cart is unchanged.", True)
            result = response.json()
            if result.get("livemode") is not False:
                raise RoomPilotError("live_payment_blocked", "A response outside Stripe test mode was blocked.")
            return result
    except httpx.HTTPError:
        raise RoomPilotError("stripe_test_network", "The test-payment outcome is uncertain. Your cart is saved; no automatic retry was made.", True) from None


async def prepare_payment(job: Job, settings: Settings, *, sender: str, seller: str, chat_session: str, save):
    check_payment_config(settings)
    validate_service_job(job, sender)
    amount = settings.service_fee_cents
    reference = "roompilot-service:" + job.id + ":" + job.fingerprint()
    state = job.payment_demo
    if state.get("verified"):
        raise RoomPilotError("already_verified", "This design's optional test service payment is already verified.")
    if state.get("session_id"):
        if state.get("reference") != reference or state.get("amount_cents") != amount or state.get("chat_session") != chat_session:
            raise RoomPilotError("payment_changed", "The saved payment no longer matches the current design or fee.")
        checkout = state["checkout"]
    else:
        # Reserve the same immutable service terms before requesting Stripe.
        job.payment_demo = {"reference": reference, "amount_cents": amount, "seller": seller,
            "buyer": sender, "chat_session": chat_session, "status": "creating", "verified": False}
        save(job)
        query = urlencode({"chat_session_id": chat_session})
        separator = "&" if "?" in settings.payment_return_url else "?"
        fields = {"ui_mode": "embedded", "redirect_on_completion": "if_required", "mode": "payment",
            "payment_method_types[0]": "card", "return_url": settings.payment_return_url + separator + "session_id={CHECKOUT_SESSION_ID}&" + query,
            "client_reference_id": reference, "metadata[job_id]": job.id, "metadata[fingerprint]": job.fingerprint(),
            "metadata[buyer]": sender, "metadata[chat_session]": chat_session,
            "metadata[service]": "roompilot_design_service", "line_items[0][quantity]": "1",
            "line_items[0][price_data][currency]": "usd", "line_items[0][price_data][unit_amount]": str(amount),
            "line_items[0][price_data][product_data][name]": "TEST ONLY - RoomPilot design service",
            "line_items[0][price_data][product_data][description]": "Optional design-service fee demo. No appliance order or real-money charge."}
        result = await stripe_api("POST", "checkout/sessions", settings, data=fields,
            idempotency="rp-service-" + hashlib.sha256((reference + ":" + str(amount)).encode()).hexdigest())
        if not str(result.get("id", "")).startswith("cs_test_") or not result.get("client_secret"):
            raise RoomPilotError("invalid_test_session", "Stripe did not return a usable embedded test session.")
        if result.get("amount_total") != amount or result.get("currency") != "usd":
            raise RoomPilotError("test_total_mismatch", "The test service total does not match the approved fee.")
        # This SDK's metadata model accepts string scalars; never include sk_test_.
        checkout = {"ui_mode": "embedded", "publishable_key": settings.stripe_test_publishable,
            "client_secret": str(result["client_secret"]), "checkout_session_id": result["id"],
            "currency": "usd", "amount_cents": str(amount)}
        job.payment_demo.update({"status": "requested", "session_id": result["id"], "checkout": checkout})
        job.record("cart", "Prepared an optional Stripe TEST design-service fee through Agent Payment Protocol. The appliance cart is unchanged.")
        save(job)
    return RequestPayment(accepted_funds=[Funds(currency="USD", amount=str(Decimal(amount) / 100), payment_method="stripe")],
        recipient=seller, deadline_seconds=1800, reference=reference,
        description=f"OPTIONAL TEST ONLY: ${Decimal(amount) / 100:.2f} RoomPilot design-service fee. No appliance purchase.",
        metadata={"stripe": checkout, "service": "roompilot_design_service", "test_only": "true"})


async def verify_commit(job: Job, settings: Settings, message: CommitPayment, *, sender: str, seller: str, chat_session: str, save):
    check_payment_config(settings)
    validate_service_job(job, sender)
    state = job.payment_demo
    if not state.get("session_id") or state.get("chat_session") != chat_session or state.get("seller") != seller or state.get("buyer") != sender:
        raise RoomPilotError("payment_session", "No test service payment is associated with this conversation.")
    try:
        amount_matches = Decimal(message.funds.amount) == Decimal(state["amount_cents"]) / 100
    except (InvalidOperation, TypeError):
        amount_matches = False
    if (message.transaction_id != state["session_id"] or message.recipient != seller or message.funds.payment_method != "stripe"
        or message.funds.currency.upper() != "USD" or not amount_matches
        or (message.reference is not None and message.reference != state["reference"])):
        raise RoomPilotError("payment_mismatch", "The payment commitment does not match this design's test service fee.")
    if state.get("verified"):
        return CompletePayment(transaction_id=message.transaction_id)
    result = await stripe_api("GET", "checkout/sessions/" + state["session_id"], settings)
    expected_metadata = {"job_id": job.id, "fingerprint": job.fingerprint(), "buyer": sender,
        "chat_session": chat_session, "service": "roompilot_design_service"}
    matches = (result.get("id") == state["session_id"] and result.get("client_reference_id") == state["reference"]
        and result.get("amount_total") == state["amount_cents"] and result.get("currency") == "usd"
        and all(result.get("metadata", {}).get(key) == value for key, value in expected_metadata.items()))
    if not matches or result.get("payment_status") != "paid" or result.get("status") != "complete":
        raise RoomPilotError("payment_unverified", "Stripe has not confirmed the matching test service payment. Your cart remains available.")
    job.payment_demo.update({"verified": True, "status": "verified", "verified_at": utcnow()})
    job.record("cart", "Verified the optional Stripe TEST design-service payment with Stripe. No appliance order was placed.")
    save(job)
    return CompletePayment(transaction_id=message.transaction_id)


def build_payment_protocol(load_for_session, save, send_text, settings_provider=Settings.from_env):
    protocol = Protocol(spec=payment_protocol_spec, role="seller")

    @protocol.on_message(CommitPayment)
    async def on_commit(ctx, sender, message):
        try:
            job = load_for_session(ctx, sender)
            response = await verify_commit(job, settings_provider(), message, sender=sender,
                seller=ctx.agent.address, chat_session=str(ctx.session), save=lambda current: save(ctx, current))
            await ctx.send(sender, response)
            await send_text(ctx, sender, "Optional design-service test payment verified. Your appliance cart is unchanged; no retailer order was placed.")
        except RoomPilotError as error:
            await ctx.send(sender, CancelPayment(transaction_id=message.transaction_id, reason=error.message))
        except Exception:
            await ctx.send(sender, CancelPayment(transaction_id=message.transaction_id, reason="Test payment could not be verified. The saved cart is unchanged."))

    @protocol.on_message(RejectPayment)
    async def on_reject(ctx, sender, message):
        try:
            job = load_for_session(ctx, sender)
            job.payment_demo["status"] = "declined"
            save(ctx, job)
        except RoomPilotError:
            pass
        await send_text(ctx, sender, "Optional payment declined. Your room preview and appliance cart remain available.")

    return protocol
