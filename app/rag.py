"""RAG: BM25 retrieval over the FAQ and price list, then a grounded answer (or a refusal)."""
import re
from functools import lru_cache
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from rank_bm25 import BM25Okapi

from app.llm import answer_from_context
from app.schemas import FaqAnswer

DATA = Path(__file__).resolve().parent.parent / "data"


def _tokens(text: str) -> list:
    return re.findall(r"\w+", text.lower())


def load_documents() -> list:
    docs = []
    for name in ("faq.md", "price_list.md"):
        for block in (DATA / name).read_text(encoding="utf-8").split("\n## ")[1:]:
            title, _, body = block.partition("\n")
            docs.append(Document(page_content=f"{title}\n{body.strip()}",
                                 metadata={"title": title.strip(), "body": body.strip(), "source": name}))
    return docs


@lru_cache
def retriever() -> RunnableLambda:
    """Top 3 entries by BM25 keyword score. A Runnable, so it appears in LangSmith traces."""
    docs = load_documents()
    index = BM25Okapi([_tokens(d.page_content) for d in docs])
    return RunnableLambda(lambda q: index.get_top_n(_tokens(q), docs, n=3), name="faq_retriever")


def ask_faq(question: str, language: str = "en") -> tuple[FaqAnswer, list]:
    docs = retriever().invoke(question)
    context = "\n\n".join(d.page_content for d in docs)
    entries = {d.metadata["title"]: d.metadata["body"] for d in load_documents()}
    result = answer_from_context(question, language, context, entries)
    return result, [d.metadata["title"] for d in docs]
