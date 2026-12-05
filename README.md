# 🛡️ LeaseShield

![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

**An AI agent you hire to check a rental lease before you sign it.**

Paste a California lease into ASI:One. LeaseShield removes your personal data, finds clauses that may break California or San José tenant law, quotes the exact text with the law and a source link, double-checks every finding, and writes an email to your landlord asking for the changes.

The first 2 issues are free. The full audit and the email cost $9, paid inside ASI:One with the Fetch.ai Payment Protocol and Stripe.

**Try it:** open [ASI:One](https://asi1.ai) and type **@leaseshield-sj hi**

## The agents

| Agent | What it does | Address |
|---|---|---|
| **LeaseShield** (orchestrator) | Talks to the user in ASI:One, runs the workflow, takes payment | `agent1qg0pgrsmtppc2cers0jdzt05qfqycjknxyxfu09hmmsp2fgsfe4uc7pt8uz` |
| Privacy Agent | Removes names, emails, phone numbers and addresses before anything is analyzed | `agent1qtr0gz9vwl0qsmtunstzlnwh2sppcgxk2vz8lefrhedzhvtp8j4kug3zq6c` |
| Clause Agent | Splits the lease into numbered clauses | `agent1qtpqqch9q8lyp2jgape45m93ksdrtet9m8gkeuasmqrrj0knv9wzvgrnl99` |
| Risk Agent | Checks every clause against 10 cited laws, plus an ASI:One LLM pass | `agent1qgtq706s5s4s6c0pdzavukvervyshlt4tq95mf6kf83entp0a2s9x9feu4t` |
| Critic Agent | Rejects any finding whose quote isn't in the lease word for word, or whose law doesn't apply | `agent1qfmdvzzew9q40m92xkrr95tn0q2utwre987cp26s8hlt2m70304a7xk8df7` |
| Negotiation Agent | Writes the landlord email in the tone the user picks | `agent1qv3s6705ewqjaswyl5mwm9nllpf00qrv763uu8j8kd0nzwugk35lz4ddask` |

```mermaid
flowchart LR
    U[User in ASI:One] <-->|Chat + Payment Protocol| O[LeaseShield orchestrator]
    O --> P[Privacy] --> C[Clause] --> R[Risk] --> K[Critic]
    K --> O
    O --> N[Negotiation]
```

## How a user hires it

1. Paste a lease, or tap **Try a sample lease**.
2. Fill in a short form (is it in San José, year built, number of units). These decide which laws apply.
3. See 2 verified issues free, then tap **Unlock for $9** and pay with the Stripe card inside ASI:One.
4. Get every issue, a coverage report and a form to pick issues and a tone.
5. Receive a ready-to-send email to the landlord.

Every step also works by typing, so it still works if a card doesn't show.

## What makes it trustworthy

- **Evidence for every finding:** exact lease quote, plain-English rule, risk level, law, source link, date checked and confidence score.
- **A second agent checks the first:** the critic agent drops any finding it can't match to the lease text and a law that applies to this unit.
- **Privacy first:** personal data is removed before any analysis or AI call. The lease is never stored.
- **Keeps working when things fail:** if the AI model is slow or down, the built-in rule engine still runs the full audit. If the payment card doesn't load, a Stripe link is sent instead.
- **Knows its limits:** leases from other states are politely declined. It gives legal information, not legal advice, and points to free local help.

## Laws covered

| Check | Law |
|---|---|
| Security deposit above the cap | Civil Code 1950.5 (AB 12) |
| Rent increase above the San José 5% limit | San José Apartment Rent Ordinance |
| Rent increase above the statewide cap | Civil Code 1947.12 (AB 1482) |
| Fees for paying by check or receiving notices | SB 611 |
| Automatic deposit deductions | Civil Code 1950.5 (AB 2801) |
| Landlord entry without notice | Civil Code 1954 |
| Waiver of tenant rights | Civil Code 1953 |
| Automatic renewal | Civil Code 1945.5 |
| Termination without just cause | Civil Code 1946.2 and San José Tenant Protection Ordinance |
| Excessive late fee | Civil Code 1671 |

The critic agent also checks whether each law applies to the unit (city, year built, number of units). All rules and source links are in [`rules.json`](rules.json).

## Run it yourself

You need Python 3.12 or newer.

```bash
git clone https://github.com/Ishan819/leaseshield.git
cd leaseshield
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

Then open the Agent Inspector link that `run.py` prints, sign in to Agentverse and click **Connect → Mailbox**. Chat with the agent from its Agentverse profile or in ASI:One.

### Keys (in `.env`)

| Setting | Where to get it | Needed? |
|---|---|---|
| `AGENT_SEED` | Any long random phrase | Yes |
| `ASI_ONE_API_KEY` | [asi1.ai](https://asi1.ai) → profile → Developer → Create API key | Optional |
| `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY` | [Stripe dashboard](https://dashboard.stripe.com/test/apikeys), test mode | Optional (without them the audit is free) |
| `AGENTVERSE_API_KEY` | [agentverse.ai](https://agentverse.ai) → profile → API Keys | Optional (registers the 5 specialist agents) |

Test card: `4242 4242 4242 4242`, any future date, any CVC.

### Test without any keys

```bash
python -m tests.test_core           # 11 unit tests
python -m tests.local_chat_test     # full chat and payment flow
python -m tests.cards_test          # the Interactive Card flow
python -m tests.natural_language_test
python -m tests.stripe_flow_test
```

## Built with

- **Fetch.ai:** uAgents, Agentverse, ASI:One, Agent Chat Protocol, Payment Protocol, ASI:One Interactive Cards, ASI:One LLM
- **Stripe** embedded checkout (test mode)

Sample leases to paste are in [`sample_leases/`](sample_leases). The project write-up is in [WRITEUP.md](WRITEUP.md).

## Team

Ishan Mishra ([@Ishan819](https://github.com/Ishan819)) and Naysa Ratra ([@naysar](https://github.com/naysar)), SJSU Fetch-a-thon 2026.

_LeaseShield provides legal information, not legal advice._
