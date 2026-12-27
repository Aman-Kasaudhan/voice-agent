"""Structured output shapes. Every model reply is validated against these."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

Slot = Literal["09-11", "11-13", "14-16", "16-18"]


class Extraction(BaseModel):
    """What one customer reply means. All fields are required so the schema is strict."""
    language: Literal["en", "hi", "hinglish"]
    appliance_problem: Optional[str] = Field(description="Problem in short English, else null")
    landmark: Optional[str] = Field(description="Address landmark, else null")
    preferred_slot: Optional[Slot] = Field(description="Closest visit slot, else null")
    slot_certainty: Literal["clear", "vague", "not_mentioned"]
    availability: Literal["available", "not_home", "wants_cancel", "another_day", "not_mentioned"]
    urgent_safety_risk: bool = Field(description="Burning smell, smoke, sparks, shock, gas leak")
    do_not_call: bool = Field(description="Customer asks not to be called again")
    question: Optional[str] = Field(description="Customer's question, translated to English, else null")


class FaqAnswer(BaseModel):
    answerable: bool = Field(description="True only if the context directly answers the question")
    answer: Optional[str] = Field(description="Short answer using only the context, else null")
