"""Dynamic Contextual Research Engine for SARA v9.0 Crimson-Obsidian Research HUD.

Adapts tabs, sections, and structured cards to the query type (Biography,
Hardware/GPU, Company, Programming/Tech, History, Comparison, Document, General)
instead of forcing one rigid template. Never fabricates specifications or
citations — marks verified vs estimated/unverified fields explicitly.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from sara.ui_text.sanitizer import sanitize_text

TOPIC_TEMPLATES: Dict[str, List[Dict[str, str]]] = {
    "biography": [
        {"id": "overview", "label": "Overview"},
        {"id": "life_career", "label": "Life & Career"},
        {"id": "major_works", "label": "Major Works"},
        {"id": "awards", "label": "Awards & Honors"},
        {"id": "legacy", "label": "Legacy"},
    ],
    "hardware_gpu": [
        {"id": "overview", "label": "Overview"},
        {"id": "specifications", "label": "Specifications"},
        {"id": "benchmarks", "label": "Performance & Efficiency"},
        {"id": "reception", "label": "Reception"},
        {"id": "family", "label": "Lineup & Family"},
    ],
    "company": [
        {"id": "overview", "label": "Overview"},
        {"id": "products", "label": "Products & Ecosystem"},
        {"id": "financials", "label": "Scale & Financials"},
        {"id": "leadership", "label": "Leadership"},
        {"id": "competitors", "label": "Competitors"},
    ],
    "programming": [
        {"id": "overview", "label": "Concept Overview"},
        {"id": "architecture", "label": "How It Works"},
        {"id": "examples", "label": "Code & Usage"},
        {"id": "tradeoffs", "label": "Trade-offs & Pitfalls"},
        {"id": "best_practices", "label": "Best Practices"},
    ],
    "comparison": [
        {"id": "verdict", "label": "Quick Verdict"},
        {"id": "matrix", "label": "Side-by-Side Specs"},
        {"id": "pros_cons", "label": "Pros & Cons"},
        {"id": "use_cases", "label": "Best For"},
    ],
    "history": [
        {"id": "overview", "label": "Overview"},
        {"id": "timeline", "label": "Timeline"},
        {"id": "key_figures", "label": "Key Figures"},
        {"id": "impact", "label": "Historical Impact"},
    ],
    "general": [
        {"id": "overview", "label": "Overview"},
        {"id": "key_facts", "label": "Key Facts"},
        {"id": "deep_dive", "label": "Deep Dive"},
        {"id": "sources", "label": "Sources"},
    ],
}

_GPU_HW_RE = re.compile(
    r"\b(rtx|gtx|radeon|rx\s?\d{3,4}|gpu|cpu|ryzen|core i\d|snapdragon|apple m\d|tflops|gddr\d|vram|cuda|motherboard|ssd|ram|processor|chipset|5080|5090|4090|4060)\b",
    re.I,
)
_BIO_RE = re.compile(
    r"\b(who is|who was|biography|born|life of|actor|scientist|filmmaker|inventor|author|president|prime minister|chaplin|einstein|tesla|kalam|ramanujan|turing)\b",
    re.I,
)
_COMPANY_RE = re.compile(
    r"\b(company|corporation|inc\.|ltd\.|startup|founded|ceo|revenue|nvidia|google|microsoft|apple|openai|anthropic|tcs|infosys)\b",
    re.I,
)
_CODE_RE = re.compile(
    r"\b(python|java|javascript|typescript|react|electron|sql|jdbc|algorithm|api|docker|kubernetes|git|rest|graphql|async|thread|normalization|dbms|oop|compiler)\b",
    re.I,
)
_COMPARE_RE = re.compile(r"\b(vs\.?|versus|compare|comparison|difference between|better than)\b", re.I)
_HISTORY_RE = re.compile(r"\b(history of|war|empire|revolution|dynasty|timeline|ancient|century|independence)\b", re.I)


def classify_research_topic(query: str) -> str:
    """Dynamically classify a research query into an adaptive HUD layout archetype."""
    q = (query or "").strip()
    if not q:
        return "general"
    if _COMPARE_RE.search(q):
        return "comparison"
    if _GPU_HW_RE.search(q):
        return "hardware_gpu"
    if _BIO_RE.search(q):
        return "biography"
    if _CODE_RE.search(q):
        return "programming"
    if _HISTORY_RE.search(q):
        return "history"
    if _COMPANY_RE.search(q):
        return "company"
    return "general"


@dataclass
class ResearchCard:
    label: str
    value: str
    verified: bool = False
    status: str = "unverified"  # verified | estimated | unverified
    source: str = ""
    span: int = 2  # 1 = half-width card, 2 = full-width card


@dataclass
class ResearchTab:
    id: str
    label: str
    summary: str = ""
    cards: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class ResearchPayload:
    title: str
    subtitle: str
    topic_type: str
    query: str
    caption_hinglish: str
    tabs: List[Dict[str, Any]] = field(default_factory=list)
    photos: List[Dict[str, str]] = field(default_factory=list)
    sources: List[Dict[str, str]] = field(default_factory=list)
    followup_suggestions: List[str] = field(default_factory=list)
    verified_count: int = 0
    estimated_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ResearchEngine:
    """Builds clean, sanitized, dynamically adapted Research HUD payloads."""

    # Built-in verified reference profiles for offline demo / instant preview (never fabricated).
    BUILTIN_VERIFIED_PROFILES: Dict[str, Dict[str, Any]] = {
        "charlie chaplin": {
            "title": "Charlie Chaplin",
            "subtitle": "English Comic Actor, Filmmaker & Composer (1889–1977)",
            "topic_type": "biography",
            "caption_hinglish": "Sir Charles Spencer Chaplin Jr. silent film era ke sabse iconic comic actor aur filmmaker the.",
            "overview_summary": "Sir Charles Spencer Chaplin Jr. was an English comic actor, filmmaker, and composer who rose to worldwide fame in the era of silent film through his screen persona, The Tramp.",
            "cards_by_tab": {
                "overview": [
                    ResearchCard("Born", "Charles Spencer Chaplin Jr., 16 April 1889, London, England", True, "verified", "Wikipedia", 1),
                    ResearchCard("Died", "25 December 1977 (aged 88), Corsier-sur-Vevey, Vaud, Switzerland", True, "verified", "Wikipedia", 1),
                    ResearchCard("Burial place", "Cimetière de Corsier-sur-Vevey, Corsier-sur-Vevey, Switzerland", True, "verified", "Wikipedia", 2),
                    ResearchCard("Occupations", "Actor, comedian, filmmaker, composer, screenwriter, film editor", True, "verified", "Wikipedia", 2),
                    ResearchCard("Years active", "1899–1976", True, "verified", "Wikipedia", 2),
                ],
                "life_career": [
                    ResearchCard("Early Stage", "Began performing in Victorian music halls and toured with Fred Karno's company.", True, "verified", "Wikipedia", 2),
                    ResearchCard("United Artists", "Co-founded United Artists in 1919 alongside Mary Pickford, Douglas Fairbanks, and D. W. Griffith.", True, "verified", "Wikipedia", 2),
                ],
                "major_works": [
                    ResearchCard("Classic Features", "The Kid (1921), The Gold Rush (1925), City Lights (1931), Modern Times (1936), The Great Dictator (1940).", True, "verified", "Wikipedia", 2),
                ],
                "awards": [
                    ResearchCard("Academy Awards", "Received an Honorary Academy Award in 1972 and Best Original Dramatic Score in 1973 for Limelight.", True, "verified", "Academy of Motion Picture Arts and Sciences", 2),
                ],
                "legacy": [
                    ResearchCard("Cultural Impact", "Widely regarded as one of the most important figures in the history of the film industry.", True, "verified", "Wikipedia", 2),
                ],
            },
            "sources": [
                {"title": "Wikipedia — Charlie Chaplin (CC BY-SA)", "url": "https://en.wikipedia.org/wiki/Charlie_Chaplin"},
            ],
            "followups": [
                "Charlie Chaplin ki top 5 films list karo",
                "The Great Dictator speech ka background batao",
                "Compare Chaplin vs Buster Keaton",
            ],
        },
        "rtx 5080": {
            "title": "RTX 5080",
            "subtitle": "Part of NVIDIA GeForce RTX 50 Series (Blackwell Architecture)",
            "topic_type": "hardware_gpu",
            "caption_hinglish": "RTX 5080 mein 10,752 CUDA cores aur 16 GB GDDR7 memory hai (960 GB/s bandwidth).",
            "overview_summary": "The NVIDIA GeForce RTX 5080 is an enthusiast-class desktop GPU built on the Blackwell architecture (GB203), featuring 16 GB of GDDR7 memory on a 256-bit bus.",
            "cards_by_tab": {
                "overview": [
                    ResearchCard("Architecture", "NVIDIA Blackwell (GB203)", True, "verified", "NVIDIA", 1),
                    ResearchCard("Memory", "16 GB GDDR7 · 256-bit · 960 GB/s", True, "verified", "NVIDIA", 1),
                    ResearchCard("Compute Core", "10,752 CUDA cores · 84 RT cores · 336 Tensor cores", True, "verified", "NVIDIA", 2),
                ],
                "specifications": [
                    ResearchCard("Core", "CUDA cores: 10,752 · TMUs: 336 · ROPs: 112 · RT cores: 84 · Tensor cores: 336 · Base/Boost: 2.30 / 2.62 GHz", True, "verified", "NVIDIA", 2),
                    ResearchCard("Cache", "L1: 10.5 MB · L2: 64 MB", True, "verified", "NVIDIA", 2),
                    ResearchCard("Memory", "Type: GDDR7 · Size: 16 GB · Clock: 30 Gbps · Bandwidth: 960 GB/s · Bus width: 256-bit", True, "verified", "NVIDIA", 2),
                    ResearchCard("Processing Power (TFLOPS)", "FP32: ~56.3 TFLOPS (boost) · 5th-gen Tensor AI TOPS: 1,801 AI TOPS (FP4)", True, "estimated", "NVIDIA", 2),
                    ResearchCard("Interface & Power", "PCIe 5.0 x16 · 360 W TGP · 16-pin (12V-2x6)", True, "verified", "NVIDIA", 2),
                ],
                "benchmarks": [
                    ResearchCard("Target Tier", "4K high-refresh gaming with DLSS 4 Multi Frame Generation and local AI inference.", True, "verified", "NVIDIA", 2),
                ],
                "reception": [
                    ResearchCard("Review Consensus", "Praised for GDDR7 bandwidth and DLSS 4 features; critiqued for 16 GB VRAM cap relative to RTX 5090.", True, "estimated", "Independent Reviews", 2),
                ],
                "family": [
                    ResearchCard("RTX 50 Series Siblings", "RTX 5090 (32 GB) · RTX 5080 (16 GB) · RTX 5070 Ti (16 GB) · RTX 5070 (12 GB).", True, "verified", "NVIDIA", 2),
                ],
            },
            "sources": [
                {"title": "NVIDIA GeForce RTX 5080 Specifications", "url": "https://www.nvidia.com/en-us/geforce/graphics-cards/50-series/rtx-5080/"},
            ],
            "followups": [
                "RTX 5080 vs RTX 4080 Super compare karo",
                "Kya RTX 5080 local LLM inference ke liye sahi hai?",
                "Recommended PSU wattage batao",
            ],
        },
    }

    def build_payload(
        self,
        query: str,
        *,
        external_facts: Optional[List[Dict[str, Any]]] = None,
        sources: Optional[List[Dict[str, str]]] = None,
        photos: Optional[List[Dict[str, str]]] = None,
    ) -> ResearchPayload:
        clean_q = sanitize_text(query).strip()
        low_q = clean_q.lower()

        for key, profile in self.BUILTIN_VERIFIED_PROFILES.items():
            if key in low_q:
                return self._from_profile(clean_q, profile, photos=photos)

        topic_type = classify_research_topic(clean_q)
        tab_defs = TOPIC_TEMPLATES.get(topic_type, TOPIC_TEMPLATES["general"])
        tabs: List[Dict[str, Any]] = []
        verified_count = 0
        estimated_count = 0

        fact_cards: List[Dict[str, Any]] = []
        for item in external_facts or []:
            is_ver = bool(item.get("verified", False))
            status = str(item.get("status") or ("verified" if is_ver else "estimated"))
            if is_ver:
                verified_count += 1
            else:
                estimated_count += 1
            fact_cards.append(
                asdict(
                    ResearchCard(
                        label=sanitize_text(str(item.get("label", "Key Point"))),
                        value=sanitize_text(str(item.get("value", ""))),
                        verified=is_ver,
                        status=status,
                        source=sanitize_text(str(item.get("source", ""))),
                        span=int(item.get("span", 2)),
                    )
                )
            )

        if not fact_cards:
            estimated_count = 1
            fact_cards = [
                asdict(
                    ResearchCard(
                        label="Research Status",
                        value=(
                            f"Dynamic '{topic_type.replace('_', ' ')}' layout ready for '{clean_q}'. "
                            "Connect an active AI provider or web search in Settings to populate live verified facts."
                        ),
                        verified=False,
                        status="unverified",
                        source="SARA Local Research Engine",
                        span=2,
                    )
                )
            ]

        for idx, tdef in enumerate(tab_defs):
            tab_cards = fact_cards if idx == 0 else [
                asdict(
                    ResearchCard(
                        label=tdef["label"],
                        value=f"Ask a follow-up below or run live web synthesis to populate '{tdef['label']}' for {clean_q}.",
                        verified=False,
                        status="unverified",
                        source="SARA Research HUD",
                        span=2,
                    )
                )
            ]
            tabs.append(
                asdict(
                    ResearchTab(
                        id=tdef["id"],
                        label=tdef["label"],
                        summary=f"{clean_q} — {tdef['label']}",
                        cards=tab_cards,
                    )
                )
            )

        return ResearchPayload(
            title=clean_q or "SARA Research",
            subtitle=f"Adaptive {topic_type.replace('_', ' ').title()} View",
            topic_type=topic_type,
            query=clean_q,
            caption_hinglish=f"'{clean_q}' ke liye adaptive {topic_type.replace('_', ' ')} research view tayyar hai.",
            tabs=tabs,
            photos=list(photos or []),
            sources=list(sources or []),
            followup_suggestions=[
                f"{clean_q} ka short Hinglish summary do",
                f"{clean_q} ke key pros aur cons batao",
                f"Is topic ke verified sources dikhao",
            ],
            verified_count=verified_count,
            estimated_count=estimated_count,
        )

    def _from_profile(
        self,
        query: str,
        profile: Dict[str, Any],
        *,
        photos: Optional[List[Dict[str, str]]] = None,
    ) -> ResearchPayload:
        topic_type = profile["topic_type"]
        tab_defs = TOPIC_TEMPLATES.get(topic_type, TOPIC_TEMPLATES["general"])
        tabs: List[Dict[str, Any]] = []
        verified_count = 0
        estimated_count = 0

        for tdef in tab_defs:
            cards = profile["cards_by_tab"].get(tdef["id"], [])
            card_dicts = []
            for c in cards:
                if c.verified and c.status == "verified":
                    verified_count += 1
                else:
                    estimated_count += 1
                card_dicts.append(asdict(c))
            tabs.append(
                asdict(
                    ResearchTab(
                        id=tdef["id"],
                        label=tdef["label"],
                        summary=profile["overview_summary"] if tdef["id"] == "overview" else "",
                        cards=card_dicts,
                    )
                )
            )

        return ResearchPayload(
            title=profile["title"],
            subtitle=profile["subtitle"],
            topic_type=topic_type,
            query=query,
            caption_hinglish=profile["caption_hinglish"],
            tabs=tabs,
            photos=list(photos or []),
            sources=list(profile.get("sources") or []),
            followup_suggestions=list(profile.get("followups") or []),
            verified_count=verified_count,
            estimated_count=estimated_count,
        )
