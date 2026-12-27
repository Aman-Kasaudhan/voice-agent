"""Writes finetune/samples.jsonl and validates every answer against the Extraction schema."""
import json
from pathlib import Path

from app.prompts import EXTRACT_PROMPT
from app.schemas import Extraction


def answer(language, problem=None, landmark=None, slot=None, certainty="not_mentioned",
           availability="not_mentioned", urgent=False, stop=False, question=None):
    return Extraction(language=language, appliance_problem=problem, landmark=landmark, preferred_slot=slot,
                      slot_certainty=certainty, availability=availability, urgent_safety_risk=urgent,
                      do_not_call=stop, question=question)


SAMPLES = [
    ("appliance problem", "My washing machine is not draining water",
     answer("en", problem="Washing machine not draining")),
    ("appliance problem", "फ्रिज ठंडा नहीं कर रहा है", answer("hi", problem="Refrigerator not cooling")),
    ("address landmark", "Shiv mandir ke bilkul saamne", answer("hinglish", landmark="Opposite Shiv temple")),
    ("preferred time slot", "Come between 4 and 6", answer("en", slot="16-18", certainty="clear")),
    ("preferred time slot", "Come sometime after lunch, maybe", answer("en", slot="14-16", certainty="vague")),
    ("preferred time slot", "सुबह ग्यारह से एक के बीच आइए", answer("hi", slot="11-13", certainty="clear")),
    ("appliance problem", "Actually, I will not be home", answer("en", availability="not_home")),
    ("appliance problem", "Geyser se jalne ki smell aa rahi hai",
     answer("hinglish", problem="Burning smell from geyser", urgent=True)),
    ("address landmark", "दोबारा फोन मत करना", answer("hi", stop=True)),
    ("appliance problem", "AC pani tapka raha hai, aur kharcha kitna aayega?",
     answer("hinglish", problem="AC leaking water", question="How much will the repair cost?")),
]

out = Path(__file__).resolve().parent.parent / "finetune" / "samples.jsonl"
with out.open("w", encoding="utf-8") as f:
    for asked, reply, expected in SAMPLES:
        system, human = EXTRACT_PROMPT.format_messages(asked=asked, reply=reply)
        f.write(json.dumps({"messages": [
            {"role": "system", "content": system.content},
            {"role": "user", "content": human.content},
            {"role": "assistant", "content": json.dumps(expected.model_dump(), ensure_ascii=False)},
        ]}, ensure_ascii=False) + "\n")
print(f"wrote {len(SAMPLES)} samples")
