"""Only whole-column operations are supported. Never evaluate code from a prompt."""

import re
from decimal import Decimal

OPERATORS = {
    "total": "sum",
    "sum": "sum",
    "average": "average",
    "mean": "average",
    "minimum": "minimum",
    "min": "minimum",
    "maximum": "maximum",
    "max": "maximum",
}


def numeric(data):
    return bool(data) and all(
        re.fullmatch(r"-?\d{1,15}(?:\.\d{1,8})?", x) for x in data
    )


def numeric_columns(sheet):
    if not sheet:
        return []
    return [
        h
        for i, h in enumerate(sheet["headers"])
        if numeric([row[i] for row in sheet["rows"] if row[i]])
    ]


def operation(question, docs):
    words = re.sub(r"\s+", " ", question.lower().strip(" .?!")).strip()
    if not any(d.sheet for d in docs):
        return None
    match = re.fullmatch(
        r"(?:(?:what is|what's|calculate|show me|give me|find) )?(?:the )?"
        r"(total|sum|average|mean|min|minimum|max|maximum) (?:of )?(?:the )?(.+)",
        words,
    )
    if not match:
        return None
    op, column = match.groups()
    if not any(
        column.startswith(h.lower())
        for d in docs
        if d.sheet
        for h in d.sheet["headers"]
    ):
        return None
    return OPERATORS[op], column


def calculate(op, column, docs):
    matches = [
        (doc, i)
        for doc in docs
        if doc.sheet
        for i, label in enumerate(doc.sheet["headers"])
        if label.lower() == column
    ]
    if len(matches) != 1:
        return {
            "answer": "Select one spreadsheet and ask for an entire column, such as “Total Revenue”. Filters are not supported.",
            "mode": "Guidance",
            "sources": [],
        }
    doc, idx = matches[0]
    sheet = doc.sheet
    data = [row[idx].strip() for row in sheet["rows"] if row[idx].strip()]
    if not numeric(data):
        return {
            "answer": "Use a numeric column with plain numbers. Blank cells are skipped.",
            "sources": [],
            "mode": "Guidance",
        }
    values = list(map(Decimal, data))
    result = {
        "sum": sum(values),
        "average": sum(values) / len(values),
        "minimum": min(values),
        "maximum": max(values),
    }[op]
    label = sheet["headers"][idx]
    formatted = f"{result:,.2f}" if result != int(result) else f"{int(result):,}"
    n = len(values)
    preview = "\n".join(c["text"] for c in doc.chunks[:5])[:900]
    source = {
        "document": doc.filename,
        "document_id": doc.id,
        "location": f"Rows 2–{sheet['numbers'][-1]}",
        "text": f"{op.title()} of {label} • {n} nonempty values\nFirst rows\n{preview}",
    }
    return {
        "answer": f"{op.title()} of {label} is {formatted} across {n} nonempty values.",
        "sources": [source],
        "mode": "Calculation",
    }
