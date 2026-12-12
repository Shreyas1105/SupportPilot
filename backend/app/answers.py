from __future__ import annotations

import re
from typing import Any, Optional

from .config import settings

UNVERIFIED_SOURCE = "AI-suggested, unverified"

_ACCESS_CHANGE = re.compile(
    r"\b(grant|give\s+(me|us|him|her|them|my\s+\w+)\b.{0,30}\b(access|permission|rights)|add\s+(me|us|him|her|them)\s+to\b|"
    r"(access|permissions?|rights)\s+(to|for)\b|admin(istrator)?\s+(rights|access|privileges|role)|elevat\w+|"
    r"(new\s+(joiner|starter|hire)|onboard\w*|offboard\w*|leaver|leaving\s+the\s+company)|"
    r"(remove|revoke|disable|delete)\s+(his|her|their|my|the)?\s*(access|account|permissions?)|"
    r"(shared\s+(folder|mailbox)|distribution\s+list|security\s+group|sharepoint\s+site)\s+(access|permission))",
    re.I,
)

_RISKY_STEP = re.compile(
    r"(regedit|registry|sudo|rm\s+-rf|chmod|format\s+(c:|the\s+drive|your\s+disk)|powershell|cmd\.exe|curl\s|wget\s|"
    r"disable\s+(the\s+)?(antivirus|firewall|defender|security|mfa|2fa)|turn\s+off\s+(the\s+)?(antivirus|firewall|defender)|"
    r"password|credential|passcode|token|bios|firmware|reinstall\s+windows|factory\s+reset|delete\s+(your|the)\s+(profile|data|files)|"
    r"download\s+and\s+(run|install)|run\s+as\s+administrator)",
    re.I,
)

_SUGGEST_SYSTEM = (
    "You are a cautious IT help-desk assistant. No verified knowledge-base article matched this request, so you may only "
    "offer generic, low-risk first steps that any employee can safely try. Never ask for or mention passwords, codes or credentials. "
    "Never suggest registry edits, command lines, disabling security software, reinstalling the operating system, deleting data, "
    "or downloading anything. Do not claim certainty and do not cite sources. Output 3 to 5 numbered steps, one plain sentence each, "
    "and nothing else. If you cannot suggest safe steps, output exactly: NONE"
)


def access_change_request(text: str) -> bool:
    return bool(_ACCESS_CHANGE.search(text or ""))


def restricted_reason(category: Optional[str], severity: Optional[str], text: str) -> Optional[str]:
    if category == "Security":
        return "Security incident: no automated answer is generated; a security analyst handles it."
    if severity == "Critical":
        return "Critical severity: no automated answer is generated; an engineer handles it."
    if access_change_request(text) and category in {"Access", "General IT", None}:
        return "Access change: permissions are only changed by a person who approves them."
    return None


def parse_steps(raw: str) -> list[str]:
    if not raw or raw.strip().upper().startswith("NONE"):
        return []
    steps = [re.sub(r"^\s*(?:\d+[.)]|[-*•])\s*", "", ln).strip().strip("*") for ln in raw.splitlines()]
    steps = [s for s in steps if len(s) > 12 and not s.endswith(":")]
    return steps[:5]


def generate_suggestion(llm: Any, subject: str, description: str, category: str) -> Optional[dict[str, Any]]:
    if not settings.allow_ai_suggestions or str(getattr(llm, "provider", "offline")).startswith("offline"):
        return None
    user = f"Category: {category}\nSubject: {subject}\nDescription: {description[:1500]}"
    try:
        raw = llm.generate(_SUGGEST_SYSTEM, user)
    except Exception:
        return None
    steps = parse_steps(raw)
    if len(steps) < 2 or any(_RISKY_STEP.search(s) for s in steps):
        return None
    return {"steps": [f"{s} [Source: {UNVERIFIED_SOURCE}]" for s in steps],
            "provider": getattr(llm, "provider", "unknown"), "model": getattr(llm, "model_name", "unknown")}
