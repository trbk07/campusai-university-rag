"""Identity-only handling of common descriptions of schools and degrees."""
import re
import unicodedata


# Case-sensitive complements distinguish ordinary prose from proper names.
_COMMON_PREFIX = re.compile(
    r'\b(?:[Tt]rường(?: đại học)?|[Tt]ruong(?: dai hoc)?|[Đđ]ại học|[Dd]ai hoc)'
    r'(?=\s+(?:nước ngoài|nuoc ngoai|trong nước|trong nuoc|ở nước ngoài|o nuoc ngoai)\b)'
    r'|\b(?:[Đđ]ại học|[Dd]ai hoc)(?=\s+(?:ngành|nganh|chuyên ngành|chuyen nganh)\b)'
    r'|\b(?:[Uu]niversity|[Cc]ollege|[Ss]chool)(?=\s+(?:abroad|overseas)\b)'
)


def mask_generic_institution_prefixes(text, source_names=()):
    """Remove only identity triggers; the caller retains the original question."""
    text = unicodedata.normalize('NFC', text)
    if not _COMMON_PREFIX.search(text):
        return text
    def folded(value):
        value = unicodedata.normalize('NFD', value.casefold()).replace('đ', 'd')
        return re.sub(r'[^a-z0-9]+', ' ', ''.join(c for c in value if not unicodedata.combining(c))).strip()
    names = tuple(folded(name) for name in source_names)
    def replacement(match):
        tail = folded(text[match.start():])
        # A literal source title always wins over the common-noun heuristic,
        # including user spelling without capitalization or diacritics.
        if any(tail == name or tail.startswith(name + ' ') for name in names):
            return match[0]
        following = text[match.end():]
        named = re.match(r'\s+(?:nước ngoài|nuoc ngoai|trong nước|trong nuoc|'
            r'ở nước ngoài|o nuoc ngoai|abroad|overseas)\s+([^\W_]+)', following)
        if named and (named[1][0].isupper() or named[1] in {'named', 'called', 'tên', 'ten'}):
            return match[0]
        return ' ' * len(match[0])
    return _COMMON_PREFIX.sub(replacement, text)


def comparison_role_alias(text, start, token):
    """A school-like acronym following a student role in a comparison.

    This requests identity validation; it never selects a source itself.
    Full common words/program labels remain ordinary content.
    """
    from .institution_scope import folded
    prefix = folded(text[:start])
    if not re.search(r'\b(?:so sanh|giong|khac|compare|same|different)\b', folded(text)):
        return False
    if not re.fullmatch(r'[A-Za-z]{2,12}', token):
        return False
    if folded(token) in {'nam', 'nu', 'khoa', 'nganh', 'lop', 'chuong', 'theo', 'co', 'khong',
                          'mba', 'msc', 'phd', 'bsc', 'stem'}:
        return False
    return bool(re.search(r'\b(?:hoc vien|sinh vien|students?)'
        r'(?: thac si| cao hoc| dai hoc| masters?| graduate)?$', prefix))
