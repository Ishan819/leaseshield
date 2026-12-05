# LeaseShield Clause Agent

![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

Part of **LeaseShield**, a multi-agent lease auditor for California renters. Chat with it on ASI:One: **@leaseshield-sj**

**Job:** split a residential lease into numbered clauses with headings.

- Handles numbered clauses ("4. SECURITY DEPOSIT.") and unnumbered paragraphs
- Rebuilds clause numbers when a pasted lease has lost its line breaks
- Every later finding points back to a clause number, so users can find it in their lease

**Called by:** the LeaseShield orchestrator. It does not chat with users directly.

Keywords: lease parsing, clause extraction, rental agreement structure
