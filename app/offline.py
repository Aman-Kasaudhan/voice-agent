"""Rule-based stand-in for the language model, so the project runs and tests without an API key.

It covers the phrasings in the demo and tests only. Use LLM_MODE=groq for real free text.
"""
import re

from app.schemas import Extraction, FaqAnswer

SLOT_PATTERNS = [
    ("09-11", r"\b9\s*(to|-)\s*11\b|\b9\s*(am|baje)\b|\b10\s*(am|baje)\b|morning|subah|सुबह"),
    ("11-13", r"\b11\s*(am\s*)?(to|-)\s*1\b|\b11\s*(am|baje)\b|\bnoon\b|\b12\s*baje\b"),
    ("14-16", r"\b2\s*(to|-)\s*4\b|\b[23]\s*(pm|baje)\b|after\s*lunch|afternoon|dopahar|दोपहर"),
    ("16-18", r"\b4\s*(to|-)\s*6\b|\b[45]\s*(pm|baje)\b|evening|shaam|शाम"),
]
VAGUE = r"maybe|sometime|around|after\s*lunch|morning|afternoon|evening|subah|shaam|dopahar|shayad|लगभग|शायद|सुबह|शाम|दोपहर"


def _find(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.IGNORECASE) is not None


def extract(asked: str, reply: str) -> Extraction:
    text = reply.strip()
    devanagari = _find(r"[\u0900-\u097F]", text)
    hinglish = _find(r"\b(hai|nahi|karo|baje|mera|ghar|ke paas|kal)\b", text)
    slot = next((s for s, p in SLOT_PATTERNS if _find(p, text)), None)

    if _find(r"will not be home|won'?t be home|not (be )?at home|ghar (par|pe) nahi|घर पर नहीं", text):
        availability = "not_home"
    elif _find(r"\bcancel|nahi chahiye|रद्द", text):
        availability = "wants_cancel"
    elif _find(r"next week|day after|another day|parso|monday|परसों", text):
        availability = "another_day"
    else:
        availability = "not_mentioned"

    is_question = _find(r"\?|how much|kitna|कितना|kya (aap|warranty)|do you|is there", text)
    plain = not is_question and availability == "not_mentioned"
    return Extraction(
        language="hi" if devanagari else "hinglish" if hinglish else "en",
        appliance_problem=text if plain and asked == "appliance problem" else None,
        landmark=text if plain and asked == "address landmark" else None,
        preferred_slot=slot,
        slot_certainty=("vague" if _find(VAGUE, text) else "clear" if slot else "not_mentioned"),
        availability=availability,
        urgent_safety_risk=False,   # set by app/rules.py
        do_not_call=False,          # set by app/rules.py
        question=text if is_question else None,
    )


# Offline FAQ matching: topic words that must appear -> the knowledge-base title that answers it.
FAQ_TOPICS = {
    r"visit (charge|fee)|inspection|visiting charge": "Visit and inspection charge",
    r"warranty|guarantee": "Is there a warranty on repairs?",
    r"pay|upi|cash|card": "How can I pay?",
    r"brand": "Which appliances and brands do you repair?",
}


def answer(question: str, entries: dict) -> FaqAnswer:
    for pattern, title in FAQ_TOPICS.items():
        if _find(pattern, question) and title in entries:
            return FaqAnswer(answerable=True, answer=entries[title])
    return FaqAnswer(answerable=False, answer=None)
