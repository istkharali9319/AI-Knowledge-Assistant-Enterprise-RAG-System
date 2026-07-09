from __future__ import annotations

import re

# Characters that could be used for prompt injection or XSS
_INJECTION_PATTERNS = [
    re.compile(r"ignore previous instructions", re.I),
    re.compile(r"you are now", re.I),
    re.compile(r"forget everything", re.I),
    re.compile(r"system prompt", re.I),
    re.compile(r"<script.*?>", re.I),
    re.compile(r"javascript:", re.I),
]


def sanitize_input(text: str) -> str:
    """Strip null bytes and leading/trailing whitespace."""
    return text.replace("\x00", "").strip()


def detect_prompt_injection(text: str) -> bool:
    """Return True if prompt injection patterns are detected."""
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            return True
    return False


def sanitize_filename(filename: str) -> str:
    """Remove path traversal sequences and special characters from filenames."""
    filename = filename.replace("..", "").replace("/", "").replace("\\", "")
    return re.sub(r"[^\w\-_\. ]", "", filename)
