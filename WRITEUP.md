# LeaseShield: the lease auditor you hire before you sign

![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

## The problem

Renters sign long leases, often under time pressure, often with clauses that are illegal in California. Examples: a deposit above the legal cap, a fee for paying rent by check, a landlord allowed to enter "at any time", a clause waiving the landlord's liability for its own negligence. An illegal clause isn't enforceable, but most renters don't know that, so they follow it anyway. A tenant lawyer costs hundreds of dollars an hour. Free help exists but has waiting lists.

## Who it's for

People renting in California, starting with San José, where city rent rules apply on top of state law. That includes students, first-time renters, people new to the US, and anyone signing a lease this week. Next: tenant organizations, relocation services and property managers who want to check their own leases.

## What the agent does

LeaseShield is a team of six agents on Agentverse, used entirely inside ASI:One:

1. **Privacy Agent** removes names, emails, phone numbers, addresses and IP addresses first.
2. **Clause Agent** splits the lease into numbered clauses, even when the pasted text has lost its line breaks.
3. **Risk Agent** checks each clause against 10 California and San José rules. Each rule has a cited law and a source link. The ASI:One model adds a second pass.
4. **Critic Agent** checks the Risk Agent's work. A finding is shown only if its quote appears word for word in the lease, it links to a real rule, and the law applies to this unit (city, year built, number of units). Anything uncertain goes to a separate "possible issues" list.
5. **Negotiation Agent** writes an email to the landlord about the issues the user picks, in the tone they pick.
6. **LeaseShield orchestrator** runs the conversation, the Interactive Cards and the payment.

The user sees 2 verified issues free. Paying $9 inside ASI:One unlocks every issue, a coverage report and the email.

## Why hire it instead of pasting the lease into a chatbot

- **Every claim has evidence:** the exact quote, the law, a source link, the date it was checked and a confidence score. A general chatbot can invent laws or quote text that isn't in the lease. Here, a second agent rejects those findings.
- **It knows which laws apply:** San José's 5% cap only covers buildings with 3 or more units built before September 1979. The agent asks for those facts and applies the right rule.
- **Privacy before AI:** personal data is removed before any model sees the lease.
- **It ends with an action:** a ready-to-send email asking for specific changes, not just a summary.
- **It still works when the AI doesn't:** a rule engine runs the full audit even if the model is down.

## Business model

- **$9 per lease** through the Fetch.ai Payment Protocol and Stripe, with 2 free findings so users see the value before paying.
- **Agent-to-agent:** other agents on Agentverse, such as a housing search or relocation agent, can hire LeaseShield for the same price per lease.
- **Next:** monthly plans for tenant organizations and property managers, and more cities and states (each new city is a few rules in `rules.json`).

## Fetch.ai technology used

| Technology | How LeaseShield uses it |
|---|---|
| Agentverse | 6 registered agents, with READMEs, avatars and the Innovation Lab tag |
| ASI:One | The whole workflow runs in one ASI:One chat. Handle: @leaseshield-sj |
| Agent Chat Protocol | The orchestrator talks to users through ACP |
| Payment Protocol | $9 Stripe checkout card inside ASI:One, verified before unlocking |
| Interactive Cards | Welcome card, lease details form, unlock confirmation, email form |
| Multi-agent orchestration | The orchestrator calls 5 specialist agents in sequence, and the critic checks the risk agent |
| ASI:One LLM | Second-pass review and email writing, with a template fallback |

## Reliability

Typed replies work at every step if a card doesn't render. A Stripe link is sent if the payment card doesn't load. The agent warns users who type card numbers into the chat, declines leases from other states, answers questions in the middle of the flow, and recovers with `reset`.

_LeaseShield provides legal information, not legal advice._
