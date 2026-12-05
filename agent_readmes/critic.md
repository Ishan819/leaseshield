# LeaseShield Critic Agent

![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

Part of **LeaseShield**, a multi-agent lease auditor for California renters. Chat with it on ASI:One: **@leaseshield-sj**

**Job:** check the Risk Agent's work before anything reaches the user.

A finding is approved only if:
1. its quote appears word for word in the lease,
2. it links to a real rule with a cited law,
3. that law applies to this unit (city, year built, number of units), and
4. a second-opinion review by the ASI:One model doesn't object.

Uncertain findings go to a separate "possible issues" list. It also reports which checks could not be fully evaluated.

**Called by:** the LeaseShield orchestrator.

Keywords: verification, fact checking, legal citation check, AI critic
