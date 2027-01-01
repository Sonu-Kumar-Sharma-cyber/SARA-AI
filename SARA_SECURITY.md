# SARA Security & Guardian Policy
- **Centralized Enforcement:** `sara/guardian/sara_guardian_core.py` enforces 4 risk tiers (`read`, `reversible`, `consequential`, `irreversible`) across 3 autonomy modes (`observer`, `balanced`, `autonomous`).
- **Prompt-Injection Defense:** Any request with `origin="external"` (webpages, emails, screenshots, documents) is unconditionally denied for non-read actions. Plans marked `tainted=True` cannot rely on standing permissions for consequential actions.
- **Single-Use Argument-Bound Approvals:** Approvals expire after 10 minutes, bind via SHA-256 to `(capability, canonical_args)`, and can only be redeemed once.
- **Tamper-Evident Audit Ledger:** Every Guardian decision, grant, approval, and emergency stop is chained in SQLite (`sara_audit_ledger`) with SHA-256 `prev_hash -> entry_hash` verification (`verify_chain()`).
- **Owner-Only Emergency Stop:** `emergency_stop()` cancels all pending approvals and blocks all non-read actions until the owner explicitly calls `resume(Origin.OWNER)`.
