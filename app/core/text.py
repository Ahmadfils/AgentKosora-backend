"""Text helpers shared by OCR, agents and legacy endpoints."""

import re

_PAGE_MARKER = re.compile(r"\[Page\s+\d+\]\s*", re.IGNORECASE)
_EXPLICIT_MARKER = re.compile(
    r"(?:^|\n)[ \t]*(?:question|q\.?)[ \t]*(\d{1,3})[ \t]*[).:\-\u2013]\s*",
    re.IGNORECASE,
)
_NUMBERED_MARKER = re.compile(
    r"(?:^|\n)[ \t]*(\d{1,3})[ \t]*[).:\-\u2013]\s+",
    re.IGNORECASE,
)


def strip_page_markers(text: str) -> str:
    return _PAGE_MARKER.sub("", text or "")


def _find_markers(text: str) -> list[tuple[int, int, int]]:
    """Return ``(number, start, end)`` for question markers, preferring explicit ones."""
    explicit = list(_EXPLICIT_MARKER.finditer(text))
    matches = explicit or list(_NUMBERED_MARKER.finditer(text))
    return [(int(m.group(1)), m.start(), m.end()) for m in matches]


def detect_question_count(text: str) -> int:
    cleaned = strip_page_markers(text)
    numbers = [number for number, _, _ in _find_markers(cleaned)]
    numbers += [int(value) for value in re.findall(r"(?:question|q)\s*(\d{1,3})", cleaned, re.I)]
    numbers += [int(value) for value in re.findall(r"\((\d{1,3})\)", cleaned)]
    return max([1, *numbers])


def segment_answers(text: str, expected_questions: int) -> list[str]:
    """Split a student's OCR text into one answer per expected question."""
    expected = max(1, expected_questions)
    cleaned = strip_page_markers(text)
    markers = _find_markers(cleaned)
    if not markers:
        return [cleaned.strip(), *[""] * (expected - 1)]

    segments: dict[int, str] = {}
    for index, (number, _, end) in enumerate(markers):
        body_end = markers[index + 1][1] if index + 1 < len(markers) else len(cleaned)
        segments.setdefault(number, cleaned[end:body_end].strip())

    answers = [segments.get(number, "") for number in range(1, expected + 1)]
    if not any(answers):
        return [cleaned.strip(), *[""] * (expected - 1)]
    return answers


def extract_questions_from_text(text: str) -> list[dict]:
    """Best-effort fallback when no exam questions are available."""
    cleaned = strip_page_markers(text)
    markers = _find_markers(cleaned)
    questions: list[dict] = []
    for index, (number, _, end) in enumerate(markers):
        body_end = markers[index + 1][1] if index + 1 < len(markers) else len(cleaned)
        body = cleaned[end:body_end].strip()
        if len(body) > 10:
            questions.append(
                {
                    "number": number,
                    "text": body[:500],
                    "type": "unknown",
                    "max_points": 1.0,
                    "correct_answer": "",
                    "keywords": [],
                }
            )
    return questions


def truncate_middle(text: str, max_length: int) -> str:
    if len(text) <= max_length:
        return text
    head = max_length // 2
    tail = max_length - head - 3
    return f"{text[:head]}...{text[-tail:]}"
