from functools import lru_cache
import re
import unicodedata


def folded(text):
    text=unicodedata.normalize('NFD',str(text).casefold()).replace('đ','d')
    return ' '.join(re.findall(r'[a-z0-9]+',''.join(c for c in text if not unicodedata.combining(c))))


@lru_cache(maxsize=512)
def academic_acronyms(content):
    if len(content)>256000:return frozenset()
    text=folded(content)
    starts=re.finditer(r'\b(?:giao duc|ky nang|kien thuc|chuan dau ra|chuong trinh dao tao)\b',text)
    stop={'va','hoac','la','duoc','khong','chi','co','gom','doi','theo','trong','cua','phai','yeu','giup','trang','voi','cho'}
    found=set()
    for match in starts:
        words=match[0].split()
        for word in text[match.end():].split()[:6]:
            if word in stop or not word.isalpha():break
            words.append(word)
        if 3<=len(words)<=8:found.add(''.join(word[0] for word in words))
    return frozenset(found)


@lru_cache(maxsize=4)
def _academic_vocabulary(contents):
    return frozenset().union(*(academic_acronyms(content) for content in contents))


def mask_reference_tokens(raw,documents,source_names):
    visible=list(raw)
    roman=r'[IVXLCDM]+(?!\w)'
    locator=(r'\b(?i:học k[ỳìiy]|hoc k[yi]|chương|chuong|mục|muc|phần|phan|bảng|bang|'
        r'semesters?|terms?|chapters?|sections?|parts?|tables?)\s+('
        +roman+r'(?:\s*(?:(?i:và|va|and|or|hoặc|hoac)|[,/–-])\s*'+roman+r')*)')
    valid=re.compile(r'M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})')
    for match in re.finditer(locator,raw):
        prefix=folded(raw[max(0,match.start()-90):match.start()])
        if re.search(r'\b(?:truong(?: dai hoc)?|dai hoc|hoc vien|university|college|institute|school)\s*$',prefix):continue
        for token in re.finditer(r'\b[IVXLCDM]+\b',match[1]):
            if valid.fullmatch(token[0]):
                start=match.start(1)+token.start();end=match.start(1)+token.end()
                visible[start:end]=' '*(end-start)
    candidates=list(re.finditer(r'(?<!\w)[A-ZĐ]{3,12}(?:-[A-ZĐ]{1,8})?(?!\w)',raw))
    if not candidates:return ''.join(visible)
    contents=tuple(str(item.get('content','')) for doc in documents for item in doc.get('items',[]))
    academic=(_academic_vocabulary(contents) if len(contents)<=4096 and sum(map(len,contents))<=1000000
              else _academic_vocabulary.__wrapped__(contents))
    known=set()
    for name in source_names:
        words=folded(name).split()
        distinctive=[w for w in words if w not in {'truong','dai','hoc','dh','university','college','institute','of','and','the'}]
        known.add(''.join(w[0] for w in words))
        known.update(''.join(w[0] for w in distinctive[i:i+size]) for size in range(2,7) for i in range(len(distinctive)-size+1))
    for match in candidates:
        token=folded(match[0]).replace(' ','')
        if token not in academic or token in known:continue
        before=folded(raw[max(0,match.start()-90):match.start()])
        after=folded(raw[match.end():match.end()+100])
        if re.search(r'\b(?:truong(?: dai hoc)?|dai hoc|hoc vien|university|college|institute|school|o|tai|ben|at|from)\s*$',before):continue
        counted=re.search(r'\b(?:tinh|bao gom|loai tru|chua ke|hoc phan|mon hoc|mon|khoi kien thuc)\s*$',before)
        typed=re.match(r'^(?:co\s+)?(?:duoc\s+)?(?:coi\s+)?(?:la\s+)?(?:hoc phan|mon hoc|tin chi|khoi luong)\b',after)
        if counted or typed:visible[match.start():match.end()]=' '*(match.end()-match.start())
    return ''.join(visible)
