import re
import unicodedata


def document_owner_hint(question):
    from .institution_scope import _ACADEMIC, _CONTEXT, _GENERIC, folded
    raw = unicodedata.normalize('NFC', question.partition(_CONTEXT)[0])
    quoted = [m.span() for m in re.finditer(r'"[^"\n]*"|“[^”\n]*”|`[^`\n]*`', raw)]
    pattern = (r'\b(?i:ctđt|ctdt|chương trình đào tạo|chuong trinh dao tao|curriculum)'
               r'\s+(?:[Cc]ủa\s+|[Cc]ua\s+|[Oo]f\s+)?([A-Z]{3,12})(?!\w)')
    matches = list(re.finditer(pattern, raw))
    if any(re.match(r'\s*(?:(?i:và|va|and)|[/,&])\s*[A-Z]{3,12}(?!\w)', raw[m.end():])
           for m in matches):
        return ''
    hints = {match[1] for match in matches
             if not any(start < match.end() and match.start() < end for start, end in quoted)
             and folded(match[1]) not in _ACADEMIC | _GENERIC
             and folded(match[1]) not in {'httt', 'cntt', 'api', 'ocr', 'json', 'stem'}}
    return next(iter(hints)) if len(hints) == 1 else ''
