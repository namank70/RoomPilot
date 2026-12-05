"""ASI:One card payloads; the app shell remains ASI:One's own UI."""
import json

from roompilot_models import Job, STYLES


def card(kind: str, payload: dict, *, terminal=False) -> dict[str, str]:
    metadata = {"card_protocol_version": "1", "requires_card_interaction": "false" if terminal else "true",
                "card_kind": kind, "card_payload": json.dumps(payload, separators=(",", ":")), "preferred_drawer_width_px": "680"}
    if terminal:
        metadata["is_terminal"] = "true"
    return metadata


def intake_card(selection: dict) -> dict:
    return card("form", {"title": "Your kitchen, reimagined", "fields": [
        {"name": "access_code", "kind": "text", "label": "Demo access code", "required": True},
        {"name": "style", "kind": "select", "label": "Appliance style", "required": True,
         "options": [{"value": s, "label": s} for s in STYLES]},
        {"name": "budget_usd", "kind": "number", "label": "Total appliance budget (USD)", "required": True},
        {"name": "appliance_set", "kind": "select", "label": "Appliances to replace", "required": True,
         "options": [{"value": "oven,microwave,sink", "label": "Oven, microwave, and sink"},
                     {"value": "oven,microwave", "label": "Oven and microwave"},
                     {"value": "oven,sink", "label": "Oven and sink"},
                     {"value": "microwave,sink", "label": "Microwave and sink"},
                     {"value": "oven", "label": "Oven only"}, {"value": "microwave", "label": "Microwave only"},
                     {"value": "sink", "label": "Sink only"}]},
        {"name": "notes", "kind": "text", "label": "Appliances to replace / preferences"}],
        "submit_cta": {"label": "Find my kitchen upgrades", "selection": selection}})


def products_card(job: Job, selection_for) -> dict:
    items = []
    for product in job.products:
        chosen = product.id in job.selected_ids
        item = {"id": product.id, "title": product.title,
            "subtitle": f"{product.retailer} · {product.finish or product.category}",
            "secondary_text": f"${product.price_cents / 100:,.2f}" if product.price_cents else "Price unavailable",
            "badges": [{"label": "Recommended" if chosen else "Alternative", "variant": "success" if chosen else "info"},
                       {"label": "Page price" if product.verification == "page_verified" else "Search quote", "variant": "info"}],
            "primary_cta": {"label": "Use this " + product.category, "selection": selection_for("select", {"product_id": product.id})}}
        if product.image_url:
            item["image"] = product.image_url
        items.append(item)
    return card("carousel", {"title": "Appliances selected for your space", "subtitle": "Review product sources and choose one per category.", "items": items})


def review_card(job: Job, selection_for) -> dict:
    rows = [{"label": p.category.title(), "value": p.title} for p in job.chosen()]
    rows += [{"label": "Appliance subtotal", "value": f"${job.review.get('total_cents', 0) / 100:,.2f}"},
             {"label": "Budget", "value": f"${job.brief.budget_cents / 100:,.2f}"},
             {"label": "Installation fit", "value": "Measurements and connections need confirmation"}]
    label = "Save these appliances to my cart"
    action = "cart"
    return card("review", {"title": "Review products and save your cart",
        "summary_rows": rows,
        "approve_cta": {"label": label, "selection": selection_for(action, {"fingerprint": job.fingerprint()}), "primary": True},
        "reject_cta": {"label": "Keep browsing", "selection": selection_for("browse", {})}})


def cart_card(job: Job, selection_for) -> dict:
    items = []
    for product in job.cart.get("items", []):
        children = []
        if product.get("image_url"):
            children.append({"type": "image", "src": product["image_url"], "alt": product["title"], "aspect_ratio": "4:3"})
        children.extend([{"type": "heading", "level": 3, "value": product["title"]},
            {"type": "text", "value": f"{product['retailer']} · Quantity 1 · ${product['line_total_cents'] / 100:,.2f}"}])
        items.append({"children": children})
    return card("custom", {"root": {"type": "section", "title": "Your appliance cart",
        "subtitle": "Saved inside RoomPilot. No payment or retailer order.", "children": [
            {"type": "list", "items": items}, {"type": "divider"},
            {"type": "heading", "level": 2, "value": f"Subtotal: ${job.cart.get('subtotal_cents', 0) / 100:,.2f}"},
            {"type": "text", "style": "muted", "value": "Before tax, delivery, and installation. Confirm prices and fit with the retailers."},
            {"type": "button", "label": "Review products", "action": {"selection": selection_for("browse", {})}}]}})


def summary_text(job: Job) -> str:
    lines = ["Your selected appliances:"]
    for p in job.chosen():
        price = f"${p.price_cents / 100:,.2f}" if p.price_cents else "Price unavailable"
        lines.append(f"- **{p.category.title()}**: [{p.title}]({p.source_url}) — {price}")
    lines.append(f"\nSubtotal: **${job.review.get('total_cents', 0) / 100:,.2f}**, before tax, delivery, and installation.")
    lines.extend("- " + w for w in job.review.get("warnings", []))
    return "\n".join(lines)
