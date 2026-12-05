# RoomPilot

Plan kitchen appliance upgrades from one ASI:One conversation: upload a photo,
choose a style and budget, review real products with retailer photos and links,
then approve and save an itemized planning cart.

Repository: https://github.com/namank70/RoomPilot

Concierge handle: **@roompilot** in ASI:One.
Concierge address: `agent1qv9sfr6smrt2ptrchx726r480cw852y8kqkkrxk3v88mhhw50cktgwlgtvr`.
Request the private demo access code from the project team.

## Eight agents

| Agent | Useful work | Model/API use |
|---|---|---|
| Concierge | Conversation, approvals, session storage, signed handoffs, recovery | No model call |
| Room Analyst | Analyze the uploaded kitchen photo and record unknown measurements | Claude vision |
| Style Planner | Choose finishes, palette, and product search terms | Claude |
| Product Scout | Search real US retailer listings and retrieve image URLs from product pages | Claude native web search + retailer pages |
| Budget Planner | Select a complete affordable combination | Deterministic |
| Compatibility Reviewer | Check quotes and flag unknown fit, installation, and availability | Deterministic |
| Product Gallery | Check retailer photos and retain links when photos are blocked | Bounded image downloads |
| Cart Agent | Save selected products, quantity one, source links, and subtotal | Persistent planning cart |

Product Gallery uses the existing internal `visualizer` role/address. Recovery
runs inside Concierge. Only Concierge exposes public ACP; specialists accept
signed requests from the configured Concierge. Actual addresses are in `.env.example`.

**The room photo is analyzed, not edited.** Product images come from retailer
pages. There is no generated room preview, Gemini key, or OpenAI key requirement.
A saved cart does not charge money or place retailer orders. An optional Stripe
TEST service-fee module is disabled by default and is not needed for the demo.

## Hosted setup and testing

For the existing deployment, follow [UPDATE_HOSTED.md](UPDATE_HOSTED.md). It
explains exactly where to add the Claude key and the six source-file updates.
For a new deployment, follow [DEPLOY_AGENTVERSE.md](DEPLOY_AGENTVERSE.md).

1. Open Chat with Agent for the Concierge in ASI:One.
2. Upload a kitchen JPG/PNG/WebP **under 512 KB**. Enter the private demo access
   code, choose Stainless modern, microwave only, and a $500 budget for a small test.
3. Submit and review the sourced product photos, retailer links, price labels,
   subtotal, and installation warnings.
4. Approve **Save these appliances to my cart**, then send `cart` to revisit it.

Claude API credentials and `ENABLE_PAID_CALLS=true` are needed only on Analyst,
Style Planner, and Product Scout. Product photos and cart saving need no image
model. Small private photos are relayed by Concierge to Analyst using signed
messages; no account storage API key is required for that path.

## Local development

```powershell
git clone https://github.com/namank70/RoomPilot.git
cd RoomPilot
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe scripts\build_deploy.py
.\.venv\Scripts\python.exe -m pytest -q
node --check web\app.js
```

Keep API keys only in private `.env` or Agentverse Secrets. `dist/agentverse`
contains eight generated deployment folders without keys. The optional local
console runs the same stage functions in one process; the main submitted
experience uses the hosted agents and ASI:One.

## Limits and live verification

Defaults: eight jobs per UTC day, five Claude calls per job, three native searches
per Scout request. Paid calls are off by default. Potentially billable failures
have no automatic retries. Approval tokens belong to one conversation; changed
products invalidate old cart approvals. Repeating an unchanged cart approval
reuses its cart ID.

Retailers can block photos or page downloads. Missing images are disclosed and
retailer links remain available. Search quotes are distinguished from page prices.
Confirm stock, current prices, dimensions, clearances, electrical connections,
and plumbing with the retailer or installer. Tax, delivery, installation, and
removal are excluded from the subtotal. Photo analysis cannot certify fit.

The developer confirmed the updated ASI:One workflow reached a saved cart.
The last full offline run passed 79 tests; the live greeting and registration
were previously observed. Use the recording and shared chat for reviewable live
evidence. Final video/link checks and submission confirmation remain pending.
See [PROJECT_WRITEUP.md](PROJECT_WRITEUP.md), [REQUIREMENTS_AUDIT.md](REQUIREMENTS_AUDIT.md),
and [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)
