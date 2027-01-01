"""Backwards-compatible re-export shim for SARA fast-path router.

Canonical SARA-owned module is `sara.planner.sara_fastpath`.
Upstream attribution: MIT-licensed patterns adapted from https://github.com/techgptoffical/ITACHI
(commit 63225c27faaa5bbaa6f00bf1634b80897f3fd97a).
"""
from sara.planner.sara_fastpath import *  # noqa: F401, F403
from sara.planner.sara_fastpath import get_sara_cue_path as get_itachi_cue_path
from sara.planner.sara_fastpath import play_sara_cue as play_itachi_cue
