"""BM25 with coverage checks, plus optional MiniLM cosine similarity."""

import math
import re
from collections import Counter

from app import config
from app.ai.vectorstores import chroma_store

STOP = set(
    [
        "how",
        "much",
        "many",
        "of",
        "are",
        "in",
        "the",
        "can",
        "may",
        "do",
        "did",
        "does",
        "to",
        "we",
        "a",
        "an",
        "me",
        "my",
        "i",
        "is",
        "you",
        "our",
        "for",
        "and",
        "on",
        "it",
        "if",
        "get",
        "give",
        "with",
        "be",
        "that",
        "about",
        "have",
        "what",
        "which",
        "when",
        "who",
        "where",
        "from",
        "there",
        "this",
        "per",
        "show",
        "tell",
        "please",
        "find",
        "list",
        "according",
        "all",
        "will",
        "was",
        "would",
        "has",
        "should",
        "file",
        "document",
        "explain",
    ]
)
SYNONYMS = {
    "vacation": "leave",
    "holidays": "leave",
    "remotely": "remote",
    "working": "work",
    "allowance": "limit",
    "budget": "limit",
    "deadline": "within",
    "training": "learning",
    "hotels": "hotel",
    "expenses": "expense",
    "employees": "employee",
    "days": "day",
    "used": "use",
    "using": "use",
    "developed": "develop",
    "developing": "develop",
    "built": "build",
    "created": "create",
    "technologies": "technology",
    "tools": "tool",
}

# Keep these terms for ranking. They should neither drown out a project's
# name nor match an unrelated project simply because both say "built using".
GENERIC_ACTIONS = {"use", "build", "create", "develop"}
STACK_TERMS = {"tech", "technology", "tool", "stack", "framework", "frameworks"}

# Expand phrases before removing stop words such as "from". Include the
# phrase itself so an unrelated reference to "work" alone is a weak match.
REMOTE_WORK = re.compile(
    r"\b(?:wfh|telework(?:s|ed|ing)?|telecommut(?:e|es|ed|ing)|"
    r"remote[\s-]+work(?:ing)?|"
    r"work(?:s|ed|ing)?[\s-]+(?:remotely|from[\s-]+home))\b"
)
FREQUENCY = re.compile(r"\bhow\s+(?:often|frequently)\b", re.IGNORECASE)


def focus_terms(query):
    focus = query - GENERIC_ACTIONS
    if focus & STACK_TERMS:
        focus = focus - STACK_TERMS - {"project", "application", "app"} or focus
    return focus or query


def terms(text):
    normalized, occurrences = REMOTE_WORK.subn("remote work", text.casefold())
    words = re.findall(r"[^\W_]+", normalized)
    tokens = [SYNONYMS.get(w, w) for w in words if w not in STOP and len(w) > 1]
    return tokens + ["remote work"] * occurrences


def passages(docs):
    return [
        dict(
            **chunk,
            document=doc.filename,
            document_id=doc.id,
            chunk=i,
            key=f"{doc.id}-{i}",
        )
        for doc in docs
        for i, chunk in enumerate(doc.chunks, 1)
    ]


def retrieve(question, docs, owner, semantic):
    items = passages(docs)
    if not items:
        return []
    # Frequency is answered by the passage. The actual topic selects it.
    # Keep the original question for MiniLM and the answer model.
    query = set(terms(FREQUENCY.sub(" ", question)))
    focus = focus_terms(query)
    counts = [Counter(terms(p["text"])) for p in items]
    n = len(items)
    df = Counter(word for bag in counts for word in bag)
    average = sum(c.total() for c in counts) / n or 1
    # Keep large spreadsheets out of the embedding queue. All rows remain
    # available to BM25 and exact column arithmetic.
    pool = items
    if semantic and config.PORTFOLIO:
        large = {d.id for d in docs if d.sheet and len(d.chunks) > 80}
        pool = [p for p in items if p["document_id"] not in large]
    vectors = chroma_store.search(owner, pool, question) if semantic and pool else {}
    ranked = []
    for item, bag in zip(items, counts):
        common = query.intersection(bag)
        coverage = len(focus.intersection(common)) / max(len(focus), 1)
        cosine = vectors.get(item["key"], 0)
        if (not common or coverage < 0.45) and cosine < 0.48:
            continue
        norm = 1.5 * (0.25 + 0.75 * bag.total() / average)
        bm25 = sum(
            math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            * bag[t]
            * 2.5
            / (bag[t] + norm)
            for t in common
        )
        score = coverage + bm25 / (1 + bm25) + 1.3 * cosine
        ranked.append((score, item))
    ranked.sort(key=lambda p: -p[0])
    if not ranked:
        return []
    return [item for score, item in ranked[:4] if score >= ranked[0][0] * 0.64]
