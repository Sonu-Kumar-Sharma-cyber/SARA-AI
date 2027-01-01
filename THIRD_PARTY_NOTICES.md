# SARA Third-Party Licenses & Upstream Attributions

SARA (`com.sara.desktop`) integrates verified open-source code and architectural patterns under permissive licenses while maintaining 100% original SARA product branding and user-supplied artwork.

## 1. ITACHI (`https://github.com/techgptoffical/ITACHI.git`)
- **Commit Audited:** `63225c27faaa5bbaa6f00bf1634b80897f3fd97a` (`main`)
- **License:** MIT License — Copyright (c) 2026 the ITACHI project
- **What SARA Ported:** `Guardian.cs` (4-tier risk matrix, taint safety, single-use approvals, hash-chained audit ledger → `sara/guardian/sara_guardian_core.py`) and `Planner.cs` (working-time & deadline back-scheduler → `sara/planning/sara_planner.py`).
- **NOTICE.md Compliance:** The name "Itachi" and Sharingan/Mangekyō eye patterns (`Fx.hlsl`) are explicitly excluded from SARA.

## 2. Opensky (`https://github.com/saadkamal/opensky.git`)
- **Commit Audited:** `ab4f793fb03511b06a722cbc26268b79dd7d8322` (`main`, v0.9.21)
- **License:** MIT License — Copyright (c) 2026 Saad Kamal and Opensky contributors
- **What SARA Reused/Adapted:** Electron desktop agent shell, Gemini Live & multi-provider adapters, `app/windows-memory.js`, and `app/sara-workflow-learning.js`.

## 3. Additional Reference Audits (v12.0)
- `walidboulanouar/freefall` (MIT) — architectural reference only.
- `Anil-matcha/open-skydive` (MIT) — architectural reference only.
- `KenKaiii/Roamies` (GNU AGPL-3.0) — zero code copied to preserve MIT compatibility.

---

## NVIDIA-Labs Open Computer Agent (NOCA)
- **Repository:** https://github.com/NVIDIA/NOCA.git
- **Commit:** `3e901c089916543881f0ca2b10014e2e4ef0be1e`
- **License:** Apache License 2.0 (Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES)
- **Components Adapted in SARA (`sara/precision/`):** `argument_repair.py`, `visual_tools.py` / `grid_region` coordinate zoom math, bounded idempotency guard, visual effect verification, and step compaction.
