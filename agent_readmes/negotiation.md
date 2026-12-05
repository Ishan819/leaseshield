# LeaseShield Negotiation Agent

![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

Part of **LeaseShield**, a multi-agent lease auditor for California renters. Chat with it on ASI:One: **@leaseshield-sj**

**Job:** write an email to the landlord asking to change the clauses the user picked.

- 4 tones: friendly, firm but professional, data-driven (quotes and laws), minimal change
- Mentions every selected clause by number, with the law behind each request
- Falls back to a built-in template if the AI model is unavailable

**Called by:** the LeaseShield orchestrator, after the user unlocks the full audit.

Keywords: landlord email, lease negotiation, tenant letter
