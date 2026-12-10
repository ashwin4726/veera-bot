"""Language selection, salutations, per-turn language detection."""
from __future__ import annotations

import re
from typing import Optional

HINGLISH = "hinglish"
ENGLISH = "english"

_HINDI_WORDS = {
    "hai", "hain", "haan", "han", "nahi", "nahin", "kya", "karo", "kar", "kardo", "mujhe", "aap", "aapka",
    "aapke", "theek", "thik", "chahiye", "bhai", "ji", "accha", "acha", "achha", "matlab", "abhi", "baad",
    "mein", "kaise", "kab", "kyun", "kyu", "batao", "bolo", "dijiye", "karna", "hum", "humara", "mera",
    "meri", "tum", "yeh", "woh", "bahut", "shukriya", "dhanyavad", "namaste", "chalo", "chalega", "sahi",
    "bilkul", "zaroor", "jaldi", "pehle", "lekin", "aur", "nahi", "band", "judna", "judrna",
}
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def merchant_language(merchant: dict) -> str:
    langs = [str(l).lower() for l in (merchant.get("identity", {}) or {}).get("languages", []) or []]
    return HINGLISH if "hi" in langs else ENGLISH


def customer_language(customer: Optional[dict]) -> str:
    if not customer:
        return ENGLISH
    pref = str((customer.get("identity", {}) or {}).get("language_pref", "en")).lower()
    if pref.startswith("hi"):
        return HINGLISH
    return ENGLISH


def language_instruction(lang: str, customer_pref: Optional[str] = None) -> str:
    if lang == HINGLISH:
        if customer_pref and customer_pref.strip().lower() == "hi":
            return ("Write in Hindi-leaning Hinglish (Roman script, mostly Hindi words, English for "
                    "service names/prices). Never use Devanagari.")
        return ("Write in natural Hindi-English code-mix (Roman script), the way an Indian business "
                "colleague texts on WhatsApp: English for numbers/terms, Hindi for connective phrases. "
                "Never use Devanagari.")
    if customer_pref and "-en" in customer_pref:
        return "Write in simple English (the customer prefers a regional-English mix; keep it plain and warm)."
    return "Write in clear, plain English."


def detect_language(text: str) -> Optional[str]:
    if not text:
        return None
    if _DEVANAGARI.search(text):
        return HINGLISH
    words = re.findall(r"[a-zA-Z]+", text.lower())
    if not words:
        return None
    hits = sum(1 for w in words if w in _HINDI_WORDS)
    if hits >= 2 or (hits >= 1 and len(words) <= 4):
        return HINGLISH
    return ENGLISH


def salutation(merchant: dict, category_slug: str) -> str:
    ident = merchant.get("identity", {}) or {}
    first = ident.get("owner_first_name")
    if first:
        if category_slug == "dentists":
            return f"Dr. {first}"
        return first
    name = ident.get("name")
    return f"{name} team" if name else "Hi"


def customer_salutation(customer: Optional[dict]) -> str:
    if not customer:
        return "Hi"
    name = (customer.get("identity", {}) or {}).get("name")
    return f"Hi {name}" if name else "Hi"
