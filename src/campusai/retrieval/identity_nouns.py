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
_OUTSIDE_PREFIX = re.compile(r'\b(?:[Nn]goài|[Nn]goai)\s+(?:[Tt]rường|[Tt]ruong)\b|'
    r'\b[Oo]utside\s+(?:the\s+)?(?:university|college|school)\b')
_ACADEMIC_ROLE = re.compile(
    r'\b(?:(?i:trưởng\s+(?:khoa|bộ môn|phòng|ban|đơn vị))|'
    r'[Tt]ruong\s+(?:khoa|bo mon|phong|ban|don vi))\b')
_ENROLLED_SCHOOL = re.compile(
    r'\b(?:[Tt]rường|[Tt]ruong)\s+(?:'
    r'(?:hiện\s+)?(?:đang\s+)?theo học|(?:hiện\s+)?đang học|'
    r'(?:hien\s+)?(?:dang\s+)?theo hoc|(?:hien\s+)?dang hoc)\b')
_SCHOOL_PREDICATE = re.compile(
    r'\b(?:[Tt]rường|[Tt]ruong)\b(?=\s+(?:'
    r'(?:phải|phai|sẽ|se|vẫn|van|đã|da|chưa|chua|được|duoc|không|khong|muốn|muon)\s+[^\W\d_]+'
    r'|(?:nếu|neu|khi|vì|vi|thì|thi|và|va|hoặc|hoac)\b'
    r'|mở\s+cửa\b|mo\s+cua\b'
    r'|(?:tính|tinh|xác\s+định|xac\s+dinh)\s+'
    r'(?:số|so|điểm|diem|học\s+phí|hoc\s+phi|thời\s+(?:hạn|gian)|thoi\s+(?:han|gian)|tỷ\s+lệ|ty\s+le)\b))')


def _literal_name_spans(text,source_names):
    from .institution_scope import folded
    words=list(re.finditer(r'[^\W_]+',text))
    values=[folded(word[0]) for word in words]
    protected=[]
    for name in source_names:
        name=folded(name)
        for variant in {name,name.replace('truong dai hoc ','truong ',1)}:
            tokens=variant.split()
            if not tokens:continue
            for index in range(len(values)-len(tokens)+1):
                if values[index:index+len(tokens)]==tokens:
                    protected.append((words[index].start(),words[index+len(tokens)-1].end()))
    return protected


def mask_school_predicates(text,source_names=()):
    """Lowercase modal/predicate clauses after 'school' are not new names.

    Keep literal source names and proper-name casing. This changes only the
    identity view and never supplies or selects an institution itself.
    """
    if not _SCHOOL_PREDICATE.search(text):return text
    from .institution_scope import folded
    protected=_literal_name_spans(text,source_names)
    def ordinary(match):
        if any(start<match.end() and match.start()<end for start,end in protected):return match[0]
        before=folded(text[max(0,match.start()-70):match.start()])
        if re.search(r'\b(?:truong(?: dai hoc)?|dai hoc|university|college|institute)\s*$',before):return match[0]
        return ' '*len(match[0])
    return _SCHOOL_PREDICATE.sub(ordinary,text)


def mask_academic_roles(text, source_names=()):
    """Disambiguate trưởng/trường before folding erases their distinction.

    This is an identity-only view. Literal source names (including their
    source-derived short prefix) take priority over a role interpretation.
    """
    if not _ACADEMIC_ROLE.search(text) and not _ENROLLED_SCHOOL.search(text):
        return text
    from .institution_scope import folded
    protected=_literal_name_spans(text,source_names)
    def ordinary(match):
        if any(start<match.end() and match.start()<end for start,end in protected):
            return match[0]
        before=folded(text[max(0,match.start()-70):match.start()])
        # An unknown proper institution name still needs confirmation.
        if re.search(r'\b(?:truong(?: dai hoc)?|dai hoc|university|college|institute)\s*$',before):
            return match[0]
        return ' '*len(match[0])
    # Apply to the same-length view so source-bound protection stays aligned.
    return _ENROLLED_SCHOOL.sub(ordinary,_ACADEMIC_ROLE.sub(ordinary,text))


def mask_generic_institution_prefixes(text, source_names=()):
    """Remove only identity triggers; the caller retains the original question."""
    text = unicodedata.normalize('NFC', text)
    if not _COMMON_PREFIX.search(text) and not _OUTSIDE_PREFIX.search(text):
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
    text=_COMMON_PREFIX.sub(replacement, text)
    def outside(match):
        before=folded(text[max(0,match.start()-70):match.start()])
        if re.search(r'\b(?:truong|dai hoc|university|college|institute)\s*$',before):return match[0]
        following=text[match.end():]
        # Proper names, including source-attested lowercase variants, retain
        # their identity trigger. Only ordinary outside-role predicates mask it.
        word=re.match(r'\s+([^\W_]+)',following)
        if word and word[1][0].isupper():return match[0]
        owner_tail=re.sub(r'^(?:ngoai|outside(?: the)?)\s+','',folded(match[0]+following))
        variants=(*names,*(name.replace('truong dai hoc ','truong ',1) for name in names))
        if any(owner_tail==name or owner_tail.startswith(name+' ') for name in variants):return match[0]
        predicate=re.match(r'\s*(?:[?.,;!]|$|tham gia\b|giảng dạy\b|giang day\b|hướng dẫn\b|huong dan\b|'
            r'chấm\b|cham\b|đánh giá\b|danh gia\b|nghiên cứu\b|nghien cuu\b|làm việc\b|lam viec\b|'
            r'có\b|co\b|không\b|khong\b|được\b|duoc\b|'
            r'participate\b|teach\b|supervise\b|review\b|work\b|may\b|can\b|are\b)',following)
        return ' '*len(match[0]) if predicate else match[0]
    return _OUTSIDE_PREFIX.sub(outside,text)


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


def degree_role_alias(text, start, token):
    """An acronym adjacent to a degree can name its institution in either order.

    This is an unresolved identity cue, never an alias-to-school mapping.
    Require acronym casing for bare degree phrases; ordinary discipline names
    and lowercase predicates are too ambiguous without an explicit school cue.
    """
    if not re.fullmatch(r'[A-Z]{3,12}', token):
        return False
    if token.casefold() in {'mba', 'msc', 'phd', 'bsc', 'stem', 'toeic'}:
        return False
    from .institution_scope import folded
    degree = r'(?:thac s[iy]|tien s[iy]|cao hoc|cu nhan|sau dai hoc|masters?(?: s)?|doctoral|doctorate|bachelors?(?: s)?|undergraduate|postgraduate)'
    prefix = text[:start]
    suffix = text[start + len(token):]
    before = bool(prefix and prefix[-1].isspace() and re.search(r'\b' + degree + r'$', folded(prefix)))
    after = bool(re.match(r"(?:['’]s)?\s+", suffix) and re.match(degree + r'\b', folded(suffix)))
    return before or after
