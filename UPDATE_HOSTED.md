# Update the existing eight hosted agents

The current scope uses Claude for kitchen-photo analysis, style planning, and
native web search. It shows retailer product photos and source links, then saves
an approved planning cart. It does not generate or edit room images.

The existing `visualizer` role/address is now the Product Gallery agent. Its
internal role name stays the same so existing address settings remain valid.

## Add the Claude key

Do this on Room Analyst, Style Planner, and Product Scout only:

1. Stop the agent, open Build, click the gear icon, and open Secrets.
2. Add a secret named `ANTHROPIC_API_KEY`; paste the Claude API key as its value.
3. Edit the existing `ENABLE_PAID_CALLS` secret to `true`.
4. Save. Start Style Planner and Product Scout. Update Analyst source below before restarting it.

Keep all keys out of source files, profiles, screenshots, and chat messages.
Other agents need no paid model credentials. Existing role/address/access-code
settings stay in place. Leave `ENABLE_PAYMENT_DEMO=false`.

## Copy six updated files

Run this in the project's PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\copy_hosted_update.ps1
```

The local helper copies each complete file to the clipboard and waits while you
paste and save it in Agentverse. It makes no network requests and changes no secrets.

| Existing hosted agent | Files to replace |
|---|---|
| Room Analyst | `agent.py` |
| Visualizer / Recovery slot (now Product Gallery) | `agent.py`, `roompilot_core.py` |
| Cart Agent | `roompilot_core.py` |
| Concierge | `agent.py`, `roompilot_cards.py` |

Stop these four agents before editing and start them after all six saves.
No source update is needed on Stylist, Scout, Budget, or Reviewer for this change.
For a fresh deployment, use all five current source files on every agent.

## Test and record

Use a new Concierge chat. Upload a kitchen JPG/PNG/WebP **under 512 KB**, choose
Stainless modern, microwave only, and a $500 total budget. Use your existing
private demo access code. The Concierge reads private attachments using its
agent identity and relays small images only to the signed Analyst. No account
storage API key is needed. This private relay still needs a live round-trip test.

Review real listings, product photos, retailer links, and price-source labels.
Missing or blocked product photos fall back to retailer links. Approve Save
these appliances to my cart. The cart saves one item per category and its subtotal;
it does not charge money or place retailer orders.

If the run fails, inspect only the newest logs on the agent handling that stage.
Record a working 3-5 minute ASI:One demonstration, then collect public repository,
profile, shared-chat, and video links for the official submission process.
