"""Safety rules that run on top of the model. They can only escalate, never clear a flag."""
import re

from app.schemas import Extraction

URGENT = (r"burn(ing|t)?\s*smell|smell\w*\s+(of\s+)?burn|smoke|spark|electric shock|current (lag|maar)|"
          r"gas (leak|smell)|\bfire\b|jal\w* ki (smell|badbu|mehak)|dhu+a[an]|जलने|धुआ|धुआँ|चिंगारी|करंट")
DO_NOT_CALL = (r"(do not|don'?t|never) call( me)?( again| anymore| any more)|stop calling|"
               r"(dobara|phir|aage)( se)?( mujhe)? (call|phone) (mat|na)\b|"
               r"mujhe (call|phone) mat|(दोबारा|फिर)( से)?( मुझे)? (फोन|कॉल) (मत|न)")


def apply_safety_rules(result: Extraction, reply: str) -> Extraction:
    return result.model_copy(update={
        "urgent_safety_risk": result.urgent_safety_risk or bool(re.search(URGENT, reply, re.I)),
        "do_not_call": result.do_not_call or bool(re.search(DO_NOT_CALL, reply, re.I)),
    })
