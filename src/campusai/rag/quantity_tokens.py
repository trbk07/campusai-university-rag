"""Bounded OCR spacing views shared by numeric claim and output verification."""
import re
from .course_credits import COURSE_CODE

_IDENTIFIER = re.compile(r'(?<!\w)(?:' + COURSE_CODE + r')(?!\w)', re.I)
_UPPER_IDENTIFIER = re.compile(r'(?<!\w)[A-Z]{2,}\d{2,}(?!\w)')
_BOUND = re.compile(r'\b(?:từ|tu|dưới|duoi|trên|tren|đến|den|from|below|under|above|to)(?=\d)', re.I)


def bound_spacing(text):
    """Change only whitespace at explicit bound words; preserve identifiers."""
    identifiers = [m.span() for regex in (_IDENTIFIER, _UPPER_IDENTIFIER) for m in regex.finditer(text)]
    def separate(match):
        return match[0] if any(a <= match.start() < b for a, b in identifiers) else match[0] + ' '
    return _BOUND.sub(separate, text)
