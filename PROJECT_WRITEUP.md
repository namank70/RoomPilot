# RoomPilot: hire an agent to plan your kitchen upgrades

RoomPilot turns a kitchen photograph, preferred finish, appliance categories, and
total budget into a sourced appliance shortlist and an approved planning cart,
inside one ASI:One conversation.

## Who would hire it, and why?

Homeowners, renters planning approved upgrades, landlords, and interior designers
can use RoomPilot for initial appliance research. The useful outcome is a saved,
itemized shortlist with retailer links, product photos when accessible, and a
combined subtotal. It brings room context, style preferences, budget, and product
research together before the user checks final fit and availability with a retailer
or installer. Time savings and willingness to pay have not yet been measured.

A future business model could charge for completed research/design briefs or
support an interior designer's client intake. The current demonstration saves a
planning cart; it does not sell appliances, charge a fee, or place retailer orders.

## The user experience

1. Find **@roompilot** in ASI:One or open Chat with Agent from its Agentverse profile.
2. Upload a kitchen JPG/PNG/WebP under 512 KB and complete the interactive brief.
3. Review real sourced products, retailer photos and links, price-source labels,
   the selected subtotal, and installation warnings.
4. Approve the chosen products to save an itemized cart.
5. Send `cart` to retrieve the saved result.

Private demo access is required before paid research. Obtain the code from the
team through a private judging channel. API keys stay in Agentverse Secrets.

## Integrations and eight useful agent roles

| Agent | Work |
|---|---|
| Concierge | ACP conversation, interactive cards, session state, approvals, signed handoffs, and recovery |
| Room Analyst | Claude vision analyzes the kitchen photo and records visible features and unknowns |
| Style Planner | Claude produces finishes, palette, and search terms |
| Product Scout | Claude native web search finds real retailer listings; product pages supply image URLs and structured prices |
| Budget Planner | Deterministically chooses a complete affordable combination |
| Compatibility Reviewer | Checks quote completeness and highlights unverified measurements and installation details |
| Product Gallery | Checks retailer photos and preserves source links when images are unavailable |
| Cart Agent | Saves quantity-one product lines, retailer links, and the subtotal after approval |

These are separate hosted Fetch.ai uAgents. Only Concierge exposes public ACP;
specialists accept signed work from the configured Concierge. Product Gallery
retains the internal `visualizer` role/address from the original deployment.

Claude supplies image understanding and product research. ASI:One supplies this
version's conversational entry point, discovery surface, interactive forms,
approvals, and result presentation. Agentverse hosts the agents; uAgents carries
their work messages. Claude is not presented as an ASI model, and no ASI:One LLM
API key is used. No generated room image or separate image-model API is involved.

## Reliability and limits

The code binds approvals to the current conversation and selection, invalidates
stale carts, deduplicates requests, persists progress, and avoids automatic retries
of possibly billable actions. Default limits bound daily jobs, Claude calls, and
native searches. Repeating the same unchanged cart approval reuses its cart ID.

Photos and prices may be unavailable when a retailer blocks access. Missing photos
are disclosed and links remain available. Search quotes differ from page prices.
Measurements, physical fit, stock, and final prices need independent confirmation.
Tax, delivery, installation, and removal are excluded. A room photo cannot certify fit.

## Validation and current evidence

The developer confirmed a successful ASI:One run through to a saved cart after
replacing an oversized input photo. Agent registration and the live intake form
were previously observed; all eight hosted agents were reported active. The last
full offline run passed 79 tests. The submission video and shared chat provide the
reviewable demonstration; final submission confirmation remains a user action.

## Source and setup

- Repository and setup/test instructions: https://github.com/namank70/RoomPilot
- Recording walkthrough: [DEMO_SCRIPT.md](DEMO_SCRIPT.md)
- Current eligibility checklist: [REQUIREMENTS_AUDIT.md](REQUIREMENTS_AUDIT.md)

## Agent profile links

- [Concierge](https://agentverse.ai/agents/details/agent1qv9sfr6smrt2ptrchx726r480cw852y8kqkkrxk3v88mhhw50cktgwlgtvr/profile)
- [Room Analyst](https://agentverse.ai/agents/details/agent1qgfgy4heuvycrv0zmwq7czrtsyhaurmax5gvdj7wwc3eeuk0rexsyvxrhrm/profile)
- [Style Planner](https://agentverse.ai/agents/details/agent1qvjmmkvmyuzjc0gqcd3ujg5qlnt3jmu48lhlz43kmyrtm2n7fws97hcy8j0/profile)
- [Product Scout](https://agentverse.ai/agents/details/agent1qtxvzw7003qpg8e487fa5ey2stcdadkacrark8msdu4d3x38r3n3zs0c3ds/profile)
- [Budget Planner](https://agentverse.ai/agents/details/agent1qfeqanzpasxz8w22uv3etsvjsj2ja42ydv6gg3yevy6ztdakqnz8sdqqjl5/profile)
- [Compatibility Reviewer](https://agentverse.ai/agents/details/agent1qtksdfdjvr320sephjc86a7ltm4vkmej0c8d67mc4xm7jgysgcfl6m94tjy/profile)
- [Product Gallery](https://agentverse.ai/agents/details/agent1qwzdvkas4rh2kgnyqq6pdzt2r7lmxn8eyw7v9gpcnvprmx9dae7e6z594ds/profile)
- [Cart Agent](https://agentverse.ai/agents/details/agent1qv8pgwqqm443wsppt0qm24ldy7l893frh0rd8lkwpyhefxg0cqxkq6twfwa/profile)

Profile routes follow the organizer's submission guide. Check their visibility as a judge.

Comma-separated profile URLs for the submission form:

```text
https://agentverse.ai/agents/details/agent1qv9sfr6smrt2ptrchx726r480cw852y8kqkkrxk3v88mhhw50cktgwlgtvr/profile, https://agentverse.ai/agents/details/agent1qgfgy4heuvycrv0zmwq7czrtsyhaurmax5gvdj7wwc3eeuk0rexsyvxrhrm/profile, https://agentverse.ai/agents/details/agent1qvjmmkvmyuzjc0gqcd3ujg5qlnt3jmu48lhlz43kmyrtm2n7fws97hcy8j0/profile, https://agentverse.ai/agents/details/agent1qtxvzw7003qpg8e487fa5ey2stcdadkacrark8msdu4d3x38r3n3zs0c3ds/profile, https://agentverse.ai/agents/details/agent1qfeqanzpasxz8w22uv3etsvjsj2ja42ydv6gg3yevy6ztdakqnz8sdqqjl5/profile, https://agentverse.ai/agents/details/agent1qtksdfdjvr320sephjc86a7ltm4vkmej0c8d67mc4xm7jgysgcfl6m94tjy/profile, https://agentverse.ai/agents/details/agent1qwzdvkas4rh2kgnyqq6pdzt2r7lmxn8eyw7v9gpcnvprmx9dae7e6z594ds/profile, https://agentverse.ai/agents/details/agent1qv8pgwqqm443wsppt0qm24ldy7l893frh0rd8lkwpyhefxg0cqxkq6twfwa/profile
```
