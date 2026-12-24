# Third-Party Notices & Upstream Repository Attributions

SARA v3.0 integrates and adapts components from the following upstream open-source repositories, cloned in `third_party/upstream/` for reference and reproducibility.

---

## 1. Open Skydive
- **Source URL:** https://github.com/Anil-matcha/open-skydive
- **Local Upstream Clone:** `third_party/upstream/open-skydive/`
- **License:** MIT License
- **Copyright:** Copyright (c) 2026 Freefall contributors (original work, https://github.com/walidboulanouar/freefall); Copyright (c) 2026 Open Skydive contributors
- **Imported / Adapted Modules in SARA:**
  - `sara/planner/intent_router.py` (4-path fast-path routing & streaming plan architecture)
  - `brain/planner.py`, `brain/fast_router.py`, `executor/command_parser.py`, `executor/cancellation.py`, `vision/change_detection.py` (Windows-ported equivalents of Open Skydive's change-gated capture, incremental line commands, and Esc×2 killswitch)
- **Integration Status:** **Integrated (Windows-ported; macOS SwiftUI excluded)**

---

## 2. Roamies
- **Source URL:** https://github.com/KenKaiii/Roamies
- **Local Upstream Clone:** `third_party/upstream/Roamies/`
- **License:** GNU Affero General Public License v3.0 (`AGPL-3.0-only`)
- **Full License Copy:** `app/licenses/ROAMIES-AGPL-3.0.txt` and `third_party/upstream/Roamies/LICENSE`
- **Copyright / Attribution:** Ken Kai (`https://github.com/KenKaiii/Roamies`)
- **Imported / Modified Modules in SARA:**
  - `app/sara-cursor.js` — ported and adapted from `showcase/roamies/10-dither.js` (cursor form) and `12-sidekick.js` (palette), updated for SARA v3.0 with obsidian-cyan palette, spring-follow interpolation, expressive states (`idle`, `thinking`, `working`, `happy`), and settings toggle.
- **AGPL-3.0 Compliance Note:** Full source code of `app/sara-cursor.js` and the license text (`ROAMIES-AGPL-3.0.txt`) are preserved and distributed with SARA. No desktop-pet bloat or unrelated tabs were imported.
- **Integration Status:** **Integrated (Cursor Companion Only)**

---

## 3. OpenComputer
- **Source URL:** https://github.com/andykr1k/OpenComputer
- **Local Upstream Clone:** `third_party/upstream/OpenComputer/`
- **License:** MIT License
- **Copyright:** Copyright (c) 2026 Andrew Krikorian and OpenComputer contributors
- **Imported / Adapted Modules in SARA:**
  - `sara/computer_use/opencomputer_adapter.py` — ported `scale_coordinate()` from `src/shared/coordinates.ts` and structured action/verification contracts from `src/shared/contracts.ts`, bridged onto SARA's Windows UIA/SendInput executor with cloud-first inference (no heavy local vision models required for 8 GB RAM / Core i3 laptops).
- **Integration Status:** **Integrated (Clean Adapter)**

---

## 4. Skyvern
- **Source URL:** https://github.com/Skyvern-AI/skyvern
- **Local Upstream Clone:** `third_party/upstream/skyvern/`
- **License:** GNU Affero General Public License v3.0 (`AGPL-3.0`)
- **Copyright:** Skyvern AI contributors
- **Architectural Reference & Clean-Room Alternative in SARA:**
  - `sara/browser/browser_agent.py` & `integrations/browser.py` — clean-room Windows-native Playwright/CDP + visual-fallback `BrowserAgent` with secret redaction (`redact_browser_secrets`).
- **AGPL-3.0 Licensing Note:** To keep SARA's Python core free of heavy Docker/Postgres/AGPL-3.0 server dependencies (unsuitable for an 8 GB RAM Windows 10 Core i3 laptop), **no AGPL-3.0 Skyvern source code is copied into SARA's distributed Python package**. The upstream clone is retained in `third_party/upstream/skyvern/` strictly as an architectural reference.
- **Integration Status:** **Clean-Room Equivalent Integrated (Zero AGPL-3.0 Code Copied)**

## ITACHI
- **Repository:** https://github.com/techgptoffical/ITACHI
- **Pinned Commit:** `63225c27faaa5bbaa6f00bf1634b80897f3fd97a`
- **License:** MIT License (see `third_party/upstream/ITACHI/LICENSE` and `third_party/upstream/ITACHI/NOTICE.md`)
- **Usage in SARA v6.0:**
  - Bundled MIT-licensed generated audio cues (`assets/sounds/itachi/*.wav`, `cues.json`) for tactile wake/listen/done/error feedback.
  - Ported MIT-licensed zero-LLM English/Hindi/Hinglish intent router & natural date/time parser (`sara/planner/itachi_fastpath.py`, adapted from `src/Itachi.Core/Mind/Intents.cs`).
  - Adapted MIT-licensed protected-process security list & UIA-first InvokePattern pattern (`sara/execution/multi_cursor.py`, adapted from `src/Itachi.Hands/Hands.cs`).
  - No Naruto/Itachi anime character names, trademarks, or Sharingan/Mangekyō eye patterns are used in SARA.
