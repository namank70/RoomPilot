# Deploy RoomPilot on Agentverse

The user-facing workflow stays inside ASI:One: kitchen photo, brief, sourced
product photos and links, approval, and a saved planning cart. It uses Claude
for analysis and search. No room-image generation or extra image API is required.

For the current eight existing agents, follow [UPDATE_HOSTED.md](UPDATE_HOSTED.md).

## Fresh deployment

1. Install the dependencies listed in README.md and run
   `.venv\Scripts\python.exe scripts\build_deploy.py`.
2. Create eight hosted projects. Upload the five Python files from each generated
   `dist/agentverse` role folder. The entry point is `agent.py`.
3. Set the following secrets in each agent's Build > gear > Secrets. Stop before
   editing and start after saving. Never paste keys into source or profiles.

| Agent | AGENT_ROLE | Required secrets |
|---|---|---|
| Concierge | concierge | All eight `*_ADDRESS` values; private `ROOMPILOT_ACCESS_CODE`; daily limit |
| Room Analyst | analyst | `CONCIERGE_ADDRESS`, `ANTHROPIC_API_KEY`, `ENABLE_PAID_CALLS=true` |
| Style Planner | stylist | Same Claude settings as Analyst |
| Product Scout | scout | Same Claude settings; account access to native web search |
| Budget Planner | budget | `CONCIERGE_ADDRESS` |
| Compatibility Reviewer | reviewer | `CONCIERGE_ADDRESS` |
| Product Gallery | visualizer | `CONCIERGE_ADDRESS`; no paid model key |
| Cart Agent | cart | `CONCIERGE_ADDRESS`; no paid model key |

Use `.env.example` for exact names, model defaults, and current real addresses.
Keep `LOCAL_AGENT=false`, `ENABLE_PAYMENT_DEMO=false`, and `RECOVERY_ADDRESS` blank.
The current slot previously named Visualizer or Recovery becomes Product Gallery;
keep its existing `visualizer` role/address. Only Concierge needs public ACP and
ASI availability. Specialists accept signed work only from Concierge.

4. Start specialists, then Concierge. Use each generated README as its profile.
5. Open a new Concierge chat in ASI:One and follow the small live test in README.md.
   Record actual handoffs and results before claiming multi-agent success.

## Uploaded photos and retailer images

Concierge downloads original private chat attachments as its signed agent
identity. Photos under 512 KB are relayed only to Analyst in signed work messages,
not to other specialists. This avoids creating or sharing account storage assets.
Existing HTTPS photo resources are downloaded with public URL and size checks.
No `AGENTVERSE_API_KEY` is required for the small-photo path.

Product Scout retrieves product-image URLs from actual retailer product pages.
Gallery checks the returned image data with bounded downloads. Blocked or missing
images are disclosed, with retailer links preserved. There is no generated-room
preview and cart saving does not depend on one.

## Reliability and deployment boundaries

Hosted messaging uses `ctx.send`; `HostedContext.send_raw` is unsupported. The
logger receives one formatted string without private values. Requests are
correlated and deduplicated. Recovery preserves state and requires explicit retry
for billable work. Cart approval is bound to the exact selection and conversation.

Automated authenticated deployment from this execution host was blocked because
background telemetry could not be verified. Use Agentverse's UI here. Offline
preparation scripts remain available; running them does not deploy anything.

The optional Stripe TEST service-fee module stays disabled. It is independent
of the appliance cart and cannot place a retailer order.
