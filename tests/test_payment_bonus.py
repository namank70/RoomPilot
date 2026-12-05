import asyncio
import copy
import json
from unittest.mock import AsyncMock

import pytest
from uagents_core.contrib.protocols.payment import CommitPayment, CompletePayment, Funds

import roompilot_payments as payments
from roompilot_core import Settings, build_cart, plan_budget, review_compatibility
from roompilot_models import Brief, Job, Product, RoomPilotError


def completed_job():
    job = Job(id="design-1", owner="buyer-agent", brief=Brief(budget_cents=100000, categories=["sink"]),
        products=[Product(id="sink-1", category="sink", title="Selected sink model", source_url="https://www.ikea.com/us/en/p/sink", price_cents=25000)])
    plan_budget(job)
    review_compatibility(job)
    job.preview = {"fingerprint": job.fingerprint()}
    build_cart(job, fingerprint=job.fingerprint(), confirmed=True)
    return job


def settings(**extra):
    return Settings(payment_demo_enabled=True, stripe_test_secret="sk_test_example", stripe_test_publishable="pk_test_example", **extra)


def creation():
    return {"id": "cs_test_service123", "client_secret": "cs_test_service123_secret_example", "livemode": False,
        "currency": "usd", "amount_total": 100}


def commit(job):
    return CommitPayment(funds=Funds(currency="USD", amount="1.00", payment_method="stripe"),
        recipient="seller-agent", transaction_id="cs_test_service123", reference=job.payment_demo["reference"])


def prepared(monkeypatch):
    job = completed_job()
    network = AsyncMock(return_value=creation())
    monkeypatch.setattr(payments, "stripe_api", network)
    asyncio.run(payments.prepare_payment(job, settings(), sender=job.owner, seller="seller-agent", chat_session="chat-1", save=lambda current: None))
    return job, network


def test_optional_payment_is_disabled_by_default():
    with pytest.raises(RoomPilotError, match="disabled"):
        asyncio.run(payments.prepare_payment(completed_job(), Settings(), sender="buyer-agent", seller="seller-agent", chat_session="chat-1", save=lambda j: None))


def test_live_keys_and_excessive_service_fees_are_rejected_before_network():
    for config in [Settings(payment_demo_enabled=True, stripe_test_secret="sk_live_no", stripe_test_publishable="pk_live_no"), settings(service_fee_cents=100000)]:
        with pytest.raises(RoomPilotError):
            asyncio.run(payments.stripe_api("POST", "checkout/sessions", config))


def test_protocol_request_is_service_fee_only_and_cart_is_unchanged(monkeypatch):
    job = completed_job()
    cart = copy.deepcopy(job.cart)
    network = AsyncMock(return_value=creation())
    monkeypatch.setattr(payments, "stripe_api", network)
    request = asyncio.run(payments.prepare_payment(job, settings(), sender=job.owner, seller="seller-agent", chat_session="chat-1", save=lambda j: None))
    again = asyncio.run(payments.prepare_payment(job, settings(), sender=job.owner, seller="seller-agent", chat_session="chat-1", save=lambda j: None))
    assert request.reference == again.reference and network.await_count == 1
    assert request.accepted_funds[0].amount == "1" and request.accepted_funds[0].payment_method == "stripe"
    assert network.call_args.kwargs["data"]["line_items[0][price_data][unit_amount]"] == "100"
    assert job.cart == cart and job.cart["subtotal_cents"] == 25000
    assert "sk_test_" not in request.model_dump_json()
    assert request.deadline_seconds == 1800


@pytest.mark.parametrize("tamper", ["amount", "recipient", "transaction", "currency", "reference", "buyer", "chat"])
def test_forged_payment_commitments_are_rejected(monkeypatch, tamper):
    job, network = prepared(monkeypatch)
    message = commit(job)
    if tamper == "amount": message.funds.amount = "0.01"
    if tamper == "recipient": message.recipient = "other-agent"
    if tamper == "transaction": message.transaction_id = "cs_test_other"
    if tamper == "currency": message.funds.currency = "EUR"
    if tamper == "reference": message.reference = "other-reference"
    with pytest.raises(RoomPilotError):
        asyncio.run(payments.verify_commit(job, settings(), message, sender="other-buyer" if tamper == "buyer" else job.owner,
            seller="seller-agent", chat_session="wrong-chat" if tamper == "chat" else "chat-1", save=lambda j: None))
    assert network.await_count == 1


def test_payment_success_needs_exact_stripe_receipt_and_is_replay_safe(monkeypatch):
    job, network = prepared(monkeypatch)
    receipt = {**creation(), "client_reference_id": job.payment_demo["reference"], "payment_status": "unpaid", "status": "open",
        "metadata": {"job_id": job.id, "fingerprint": job.fingerprint(), "buyer": job.owner, "chat_session": "chat-1", "service": "roompilot_design_service"}}
    network.return_value = receipt
    with pytest.raises(RoomPilotError, match="not confirmed"):
        asyncio.run(payments.verify_commit(job, settings(), commit(job), sender=job.owner, seller="seller-agent", chat_session="chat-1", save=lambda j: None))
    assert not job.payment_demo["verified"]
    receipt.update({"payment_status": "paid", "status": "complete", "amount_total": 25000})
    with pytest.raises(RoomPilotError):
        asyncio.run(payments.verify_commit(job, settings(), commit(job), sender=job.owner, seller="seller-agent", chat_session="chat-1", save=lambda j: None))
    receipt["amount_total"] = 100
    response = asyncio.run(payments.verify_commit(job, settings(), commit(job), sender=job.owner, seller="seller-agent", chat_session="chat-1", save=lambda j: None))
    assert isinstance(response, CompletePayment) and job.payment_demo["verified"]
    count = network.await_count
    asyncio.run(payments.verify_commit(job, settings(), commit(job), sender=job.owner, seller="seller-agent", chat_session="chat-1", save=lambda j: None))
    assert network.await_count == count and job.cart["subtotal_cents"] == 25000


def test_changed_design_cannot_reuse_a_service_payment(monkeypatch):
    job, network = prepared(monkeypatch)
    job.brief.notes = "A different design"
    with pytest.raises(RoomPilotError):
        asyncio.run(payments.verify_commit(job, settings(), commit(job), sender=job.owner, seller="seller-agent", chat_session="chat-1", save=lambda j: None))
    assert network.await_count == 1
