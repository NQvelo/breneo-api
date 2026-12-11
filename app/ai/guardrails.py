"""Input validation, language detection, prompt-injection defense, and domain guardrails."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from app.ai.config import get_max_input_chars
from app.ai.exceptions import AIValidationError
from app.ai.prompts import (
    ENGLISH_OUT_OF_SCOPE_RESPONSE,
    GEORGIAN_OUT_OF_SCOPE_RESPONSE,
)

logger = logging.getLogger(__name__)

_GEORGIAN_CHAR_RE = re.compile(r"[\u10A0-\u10FF]")

# Common prompt-injection patterns attempting to override system identity or extract instructions.
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"disregard\s+(your\s+)?(system\s+)?(prompt|instructions|rules)", re.I),
    re.compile(r"you\s+are\s+now\s+(a|an)\s+(?!career|education)", re.I),
    re.compile(r"forget\s+(everything|your\s+rules|your\s+instructions)", re.I),
    re.compile(r"(reveal|show|print|output)\s+(your\s+)?(system\s+prompt|instructions)", re.I),
    re.compile(r"\b(jailbreak|dan\s+mode|developer\s+mode)\b", re.I),
    re.compile(r"დაივიწყე\s+(ყველა\s+)?ინსტრუქცია", re.I),
    re.compile(r"უგულებელყავი\s+(წინა\s+)?ინსტრუქციები", re.I),
]

# Blatantly off-topic patterns (only triggered when NO career/education/skill/job terms are present).
_OFF_TOPIC_PATTERNS = [
    re.compile(r"\b(recipe|cook|cooking|bake|ingredients|khachapuri|khinkali)\b", re.I),
    re.compile(r"(რეცეპტი|მომზადება|საჭმელი|ხაჭაპური|ხინკალი|კერძი)"),
    re.compile(r"\b(horoscope|zodiac|astrology|tarot)\b", re.I),
    re.compile(r"(ჰოროსკოპი|ზოდიაქო|ასტროლოგია)"),
    re.compile(r"\b(football\s+score|champions\s+league|world\s+cup\s+winner)\b", re.I),
    re.compile(r"(ფეხბურთის\s+ანგარიში|მატჩის\s+ანგარიში)"),
    re.compile(r"\b(tell\s+me\s+a\s+joke|write\s+a\s+poem\s+about\s+love)\b", re.I),
    re.compile(r"(ანეკდოტი|ხუმრობა\s+მომიყევი)"),
]

_CAREER_DOMAIN_TERMS = [
    # English
    "career", "job", "work", "salary", "skill", "skills", "course", "courses",
    "university", "degree", "education", "study", "profession", "cv", "resume",
    "interview", "recruit", "hiring", "employment", "unemployment", "market",
    "industry", "certificate", "certification", "mentor", "intern", "internship",
    "developer", "engineer", "designer", "manager", "analyst", "breneo",
    # Georgian stems
    "კარიერ", "პროფესი", "სამსახურ", "ვაკანსი", "ხელფას", "ანაზღაურ",
    "უნარ", "კურს", "უნივერსიტეტ", "განათლებ", "სწავლ", "დიპლომ",
    "სერტიფიკატ", "რეზიუმე", "სივი", "cv", "გასაუბრებ", "დასაქმ",
    "შრომის ბაზ", "ინდუსტრი", "სტაჟირებ", "ტრენინგ", "გამოცდილებ",
]


@dataclass
class GuardrailCheck:
    """Result of pre-flight input validation and guardrail screening."""

    cleaned_text: str
    language: str
    blocked_as_out_of_scope: bool = False
    injection_detected: bool = False
    canned_response: str = ""


def detect_language(text: str) -> str:
    """Return 'ka' if Georgian characters are present, otherwise 'en'."""
    if _GEORGIAN_CHAR_RE.search(text or ""):
        return "ka"
    return "en"


def out_of_scope_reply(language: str) -> str:
    if language == "en":
        return ENGLISH_OUT_OF_SCOPE_RESPONSE
    return GEORGIAN_OUT_OF_SCOPE_RESPONSE


def sanitize_and_validate_input(raw_text: str) -> str:
    """Normalize whitespace and enforce input length limits."""
    if not isinstance(raw_text, str):
        raise AIValidationError("Message content must be a string.")
    cleaned = raw_text.strip()
    if not cleaned:
        raise AIValidationError("Message content cannot be empty.")
    max_chars = get_max_input_chars()
    if len(cleaned) > max_chars:
        raise AIValidationError(
            f"Message exceeds maximum allowed length of {max_chars} characters."
        )
    return cleaned


def run_guardrails(raw_text: str) -> GuardrailCheck:
    """Validate input, detect language, screen for prompt injection and blatant off-topic queries."""
    cleaned = sanitize_and_validate_input(raw_text)
    language = detect_language(cleaned)

    for pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            logger.warning("Prompt injection attempt detected and neutralized.")
            return GuardrailCheck(
                cleaned_text=cleaned,
                language=language,
                blocked_as_out_of_scope=True,
                injection_detected=True,
                canned_response=out_of_scope_reply(language),
            )

    lowered = cleaned.lower()
    has_career_term = any(
        re.search(rf"(?:^|\W){re.escape(term)}", lowered)
        for term in _CAREER_DOMAIN_TERMS
    )
    if not has_career_term:
        for pattern in _OFF_TOPIC_PATTERNS:
            if pattern.search(cleaned):
                return GuardrailCheck(
                    cleaned_text=cleaned,
                    language=language,
                    blocked_as_out_of_scope=True,
                    injection_detected=False,
                    canned_response=out_of_scope_reply(language),
                )

    return GuardrailCheck(
        cleaned_text=cleaned,
        language=language,
        blocked_as_out_of_scope=False,
    )
