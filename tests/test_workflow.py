import asyncio
import base64
import io
import json
from unittest.mock import AsyncMock

import pytest
from PIL import Image

import roompilot_core as core
from roompilot_models import Brief, Job, Product, RoomPilotError, money_to_cents


def product(category, price, suffix="a"):
    return Product(id=category + suffix, category=category, title=category.title() + " example model",
        source_url="https://www.ikea.com/us/en/p/" + category + suffix, retailer="IKEA", price_cents=price, verification="page_verified")


def job():
    result = Job(id="job-123", owner="agent-owner", brief=Brief(budget_cents=200000), products=[product("oven", 100000), product("microwave", 20000), product("sink", 30000)])
    core.plan_budget(result)
    core.review_compatibility(result)
    return result


def png():
    output = io.BytesIO()
    Image.new("RGB", (64, 48), "#c9c5b8").save(output, "PNG")
    return output.getvalue()


def test_money_uses_decimal_and_rejects_invalid_prices():
    assert money_to_cents("$1,099.99") == 109999
    assert money_to_cents("19.995") == 2000
    for value in ["NaN", "Infinity", "-2", "0", None]:
        with pytest.raises(ValueError):
            money_to_cents(value)


def test_budget_finds_affordable_complete_combination():
    value = job()
    value.brief.budget_cents = 100000
    value.products += [product("oven", 40000, "b"), product("sink", 10000, "b")]
    core.plan_budget(value)
    core.review_compatibility(value)
    assert value.review["complete"]
    assert value.review["total_cents"] <= 100000
    assert len(value.chosen()) == 3


def test_missing_price_and_over_budget_prevent_preview():
    value = job()
    value.products[0].price_cents = None
    core.plan_budget(value)
    core.review_compatibility(value)
    assert not value.review["can_preview"]
    value = job()
    value.brief.budget_cents = 20000
    core.plan_budget(value)
    core.review_compatibility(value)
    assert not value.review["can_preview"]


def test_selection_change_invalidates_preview_and_cart():
    value = job()
    value.preview = {"fingerprint": value.fingerprint(), "url": "https://example.com/preview.jpg"}
    value.cart = {"id": "cart_old"}
    value.products.append(product("sink", 35000, "b"))
    core.select_products(value, ["ovena", "microwavea", "sinkb"])
    assert value.preview == {} and value.cart == {}
    assert value.selection_locked


def test_duplicate_categories_and_unknown_products_rejected():
    value = job()
    value.products.append(product("sink", 35000, "b"))
    with pytest.raises(RoomPilotError, match="one product per"):
        core.select_products(value, ["ovena", "sinka", "sinkb"])
    with pytest.raises(RoomPilotError):
        core.select_products(value, ["made-up-product"])


def test_stale_or_unapproved_cart_is_rejected():
    value = job()
    value.preview = {"fingerprint": value.fingerprint()}
    with pytest.raises(RoomPilotError):
        core.validate_cart(value, value.fingerprint(), False)
    with pytest.raises(RoomPilotError):
        core.validate_cart(value, "old-quote", True)
    value.preview = {}
    core.validate_cart(value, value.fingerprint(), True)


def test_cart_is_idempotent_and_uses_selected_server_prices():
    value = job()
    fingerprint = value.fingerprint()
    value.preview = {"fingerprint": fingerprint}
    core.build_cart(value, fingerprint=fingerprint, confirmed=True)
    cart_id = value.cart["id"]
    first_created = value.cart["created_at"]
    core.build_cart(value, fingerprint=fingerprint, confirmed=True)
    assert value.cart["id"] == cart_id
    assert value.cart["created_at"] == first_created
    assert value.cart["subtotal_cents"] == 150000
    assert sum(item["line_total_cents"] for item in value.cart["items"]) == 150000
    assert all(item["quantity"] == 1 and item["source_url"] for item in value.cart["items"])
    assert value.cart["orders_placed"] is False
    assert "session_id" not in value.cart and "payment_status" not in value.cart


def test_cart_agent_runs_without_provider_keys_or_network_calls():
    value = job()
    value.preview = {"fingerprint": value.fingerprint()}
    loader, publisher = AsyncMock(), AsyncMock()
    asyncio.run(core.run_specialist("cart", value, core.Settings(), lambda j: None, loader, publisher,
        options={"fingerprint": value.fingerprint(), "confirmed": True}))
    assert value.status == "complete"
    assert value.cart["mode"] == "planning_only"
    assert value.usage == {}
    loader.assert_not_awaited()
    publisher.assert_not_awaited()


def test_unknown_outcome_keeps_usage_reserved():
    value = job()
    saves = []
    core.reserve(value, "image_generations", 1, lambda j: saves.append(dict(j.usage)))
    with pytest.raises(RoomPilotError, match="limit"):
        core.reserve(value, "image_generations", 1, lambda j: None)
    assert saves[0]["image_generations"] == 1


@pytest.mark.parametrize("url", ["http://example.com/a", "https://127.0.0.1/a", "https://[::1]/a", "https://169.254.169.254/a", "https://localhost/a", "https://private.local/a", "https://user:password@example.com/a", "https://example.com:9000/a"])
def test_private_network_and_credential_urls_are_rejected(url):
    with pytest.raises(RoomPilotError):
        core.validate_public_url(url, resolve=False)


def test_product_page_extraction_uses_structured_price_and_image():
    html = '<meta property="og:image" content="/photo.jpg"><script type="application/ld+json">' + json.dumps({"@type": "Product", "name": "Real sink", "offers": {"price": "249.95", "priceCurrency": "USD"}}) + '</script>'
    parsed = core.page_product(html, "https://www.ikea.com/us/en/p/sink")
    assert parsed["price_cents"] == 24995
    assert parsed["image_url"] == "https://www.ikea.com/photo.jpg"


def test_scout_discards_ungrounded_model_products(monkeypatch):
    value = job()
    fake_product = {"category": "sink", "title": "Invented sink", "source_url": "https://www.ikea.com/us/en/p/invented", "price_usd": "100"}
    monkeypatch.setattr(core, "claude", AsyncMock(return_value=({"products": [fake_product]}, set())))
    monkeypatch.setattr(core, "safe_download", AsyncMock(side_effect=RoomPilotError("download_failed", "Unavailable")))
    with pytest.raises(RoomPilotError, match="web sources"):
        asyncio.run(core.scout_products(value, core.Settings(), lambda j: None))


def test_product_gallery_checks_real_photos_without_paid_providers(monkeypatch):
    value = job()
    value.products[0].image_url = "https://images.example.com/oven.png"
    value.products[1].image_url = "https://images.example.com/microwave.png"
    photo = png()
    async def download(url, **kwargs):
        if "microwave" in url:
            raise RoomPilotError("download_failed", "Retailer unavailable")
        return photo, "image/png", url
    monkeypatch.setattr(core, "safe_download", download)
    provider = AsyncMock()
    monkeypatch.setattr(core, "provider_json", provider)
    asyncio.run(core.run_specialist("visualizer", value, core.Settings(), lambda j: None, AsyncMock(), AsyncMock()))
    assert value.products[0].image_url
    assert value.products[1].image_url is None
    assert len(value.review["product_images"]) == 3
    assert value.preview == {} and value.usage == {}
    assert value.review["can_cart"]
    assert value.review["fingerprint"] == value.fingerprint()
    assert any("retailer links" in warning for warning in value.review["warnings"])
    provider.assert_not_awaited()


def test_cart_completes_without_generated_room_image_or_provider_access():
    value = job()
    assert not value.preview
    asyncio.run(core.run_specialist("cart", value, core.Settings(), lambda j: None, AsyncMock(), AsyncMock(),
        options={"fingerprint": value.fingerprint(), "confirmed": True}))
    assert value.status == "complete"
    assert value.cart["subtotal_cents"] == 150000
    assert value.preview == {} and value.usage == {}


def test_recovery_preserves_products_and_saved_cart_state():
    value = job()
    core.recover(value, "visualizer", RoomPilotError("timeout", "Image timed out.", True))
    assert len(value.products) == 3
    assert value.status == "needs_attention"
    assert value.cart == {}
    assert value.errors[-1]["role"] == "visualizer"
