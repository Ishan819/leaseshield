# LeaseShield Risk Agent

![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

Part of **LeaseShield**, a multi-agent lease auditor for California renters. Chat with it on ASI:One: **@leaseshield-sj**

**Job:** find lease clauses that may break California or San José tenant law.

- 10 rule detectors, each tied to a cited law and source link: security deposit cap (AB 12), San José 5% rent cap, statewide rent cap (AB 1482), banned fees (SB 611), automatic deposit deductions, landlord entry (Civil Code 1954), waivers of rights (1953), automatic renewal (1945.5), termination without just cause, excessive late fees
- A second pass with the ASI:One model catches issues the rules miss
- Every finding carries the exact quote, risk level and confidence score

**Called by:** the LeaseShield orchestrator. Its findings are checked by the LeaseShield Critic Agent.

Keywords: illegal lease clause, tenant law, California rent cap, security deposit, junk fees
