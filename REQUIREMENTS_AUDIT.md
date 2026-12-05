# RoomPilot requirements and judging audit

Checked December 5, 2026 against the official SJSU Fetch-a-thon hackpack and the
supplied submission guide. **Current state: not submission-ready.** Local code
and offline tests do not establish hosted eligibility or a successful live demo.

Live Concierge milestone: user-supplied Agentverse logs confirm registration,
and an ASI:One screenshot confirms the RoomPilot welcome and intake form render
after a direct agent message. Concierge address:
`agent1qv9sfr6smrt2ptrchx726r480cw852y8kqkkrxk3v88mhhw50cktgwlgtvr`.
Form submission, specialist handoffs, product sourcing, product photo checks, and
the saved cart still require live verification.

Current deployment uses **eight agents**: Concierge, Analyst, Stylist, Scout,
Budget Planner, Reviewer, Product Gallery (existing visualizer role), and Cart. Recovery is handled in the
Concierge. All eight hosted projects have been created and specialist source
files uploaded. Role and address secret names have been verified for all eight
through the Agentverse API. The user reports all eight agents show Active, with
screenshots showing several specialists active. A full workflow and actual
specialist handoffs remain unverified. Provider credentials and enabling paid
calls are being configured manually; their current hosted values are unverified.
The repository URL supplied by the user is https://github.com/namank70/RoomPilot;
public access and the source upload still need verification.

## Official track and priorities

Current scope: Claude analysis/search, retailer product photos and links, approved planning cart. Generated room images have been removed at the user's request.

Track: **Best Use of Fetch.ai**. Published weights: impact/hireability 30%,
functionality 25%, Fetch technology 20%, experience/presentation 15%, creativity
10%. These weights suggest prioritizing a reliable, valuable ASI:One workflow.
Agent count alone do not establish effective collaboration or a winning entry.

## Required conditions

| Requirement | Current evidence | Remaining action |
|---|---|---|
| Agentverse registration | Concierge registration confirmed; eight hosted projects created with actual addresses recorded in .env.example | Verify specialist startup and record profile links |
| ACP | Live Concierge greeting and form reply visible in ASI:One | Verify form submission and specialist return messages |
| ASI:One discovery and use | Direct Concierge interaction works | Verify search discovery and the full workflow |
| Defined real problem | Photo-to-appliance-upgrade workflow | Show value to someone planning an upgrade |
| Meaningful tools/orchestration | Live-provider adapters and signed work messages | Complete actual search, photo checks, cart, and handoffs |
| Primary flow inside ASI:One | Attachments, forms, product cards, retailer photos, cart | Test without relying on the localhost console |
| Public GitHub and instructions | Public repository metadata verified; source upload pending | Publish the reviewed current source |

## Bonus opportunities

| Bonus | Prepared implementation | Evidence still needed |
|---|---|---|
| Collaboration | Eight agents with distinct roles and built-in recovery, correlated signed requests, preserved sessions | Live handoffs with useful outputs |
| Interactive experience | Intake form visibly renders in ASI:One; other cards prepared | Verify form submission, product carousel, approval and cart interactions |
| Reliability | Quotas, approval binding, stale-selection checks, recovery and explicit retry | Demonstrate a failure and successful recovery |
| Real-world integration | Claude search, retailer metadata, image downloads, signed photo relay | Real API responses, source links, and images |
| Viability | Bounded costs, sourced quotes, saved cart, user confirmation | Measured running cost and evidence of user value |
| Monetization | Optional Agent Payment Protocol service-fee demo | Supported client + verified test receipt; not a cart alone |

## Payment decision

The default workflow remains **photo -> products and retailer photos -> approval -> saved
planning cart**, entirely in ASI:One. It does not buy appliances or need payment.

An optional test-only design-service fee uses the actual seller Payment Protocol:
RequestPayment -> CommitPayment -> CompletePayment or CancelPayment; RejectPayment
is handled. It is disabled by default (`ENABLE_PAYMENT_DEMO=false`). Test key
prefixes, buyer/session, design fingerprint, amount, currency, and Stripe receipt
are checked. Cart value is never used as the service charge. No real funds or
retailer orders are supported.

The fee demo is an optional invoice for the design/research service. Its example
$1 amount demonstrates the mechanism; actual pricing must follow measured model,
search, and image costs. It does not establish profitable unit economics.

Fetch's Stripe example warns that ordinary ASI:One chat may not render embedded
checkout. Keep this bonus disabled unless the target client actually supports
it. Do not replace the required in-chat workflow with a separate payment website,
and do not claim this bonus merely because protocol code exists.

## Deliverables and judging access

- Public repository and actual agent addresses in the README/profile.
- Agent profile URLs, shared ASI:One demonstration chat(s), demo video, writeup.
- A 3-5 minute video performing the job in ASI:One.
- Team details and completed ASI:One Submission Agent registration; teammates join
  using the Team ID until status is Submitted. The supplied resources also
  instruct teams to submit on Devpost; obtain the official event link.

The supplied submission guide labels profile/chat URLs required in its table and
also calls optional agent/chat counts bonus evidence. Provide all URLs and all
eight real profile links to satisfy the stricter interpretation.

Give judges working in-chat demo access. Keep model limits enabled. A shared chat
can expose a demo access code: rotate any code shown in the public demo and
privately supply judges a working replacement. Existing authorized sessions remain
usable; a copied code must not become indefinite public access to paid APIs.
Confirm access-code gating with organizers if needed for direct-usability judging.

Copy `submission.example.json` to private `submission.json` and fill only evidence
actually obtained. Run `python scripts/check_submission.py`; placeholders and
unverified live claims keep the release blocked.

## Sources

- [Official hackpack, eligibility, bonuses, and scoring](https://www.fetch.ai/events/hackathons/sjsu-fetch-a-thon-2026-lwmhcc0qbwrsaef/hackpack)
- [Official linked submission guide](https://docs.google.com/document/d/1lMuekQIzmhLzGKai-Qb5j0zrsqhHTKh_mOY6f4ymifQ/edit), also supplied as SJSU Fetch-a-thon Submission Porcess.pdf.
- [Fetch Payment Protocol and Stripe example](https://innovationlab.fetch.ai/resources/docs/examples/agent-transaction/stripe-horoscope-payment-protocol)
- Supplied sjsu fetchathon resources.pdf for the additional Devpost instruction.
