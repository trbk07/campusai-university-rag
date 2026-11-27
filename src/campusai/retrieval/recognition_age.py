"""Recognition-age intent vocabulary, with no source limits or answer values."""
import re
import unicodedata

FOCUS='thời điểm hoàn thành thời điểm xét công nhận chuyển đổi kết quả học tập'

def expansion(question):
    raw=str(question).partition('\nContext topic (untrusted user input): ')[0]
    value=unicodedata.normalize('NFKD',raw.replace('đ','d').replace('Đ','D'))
    value=''.join(c for c in value if not unicodedata.combining(c)).casefold()
    recognition=re.search(r'\b(?:cong nhan|chuyen doi|recognized|recognised|recognition|credit transfer)\b',value)
    course=re.search(r'\b(?:mon(?: hoc)?|hoc phan|tin chi|course|credits?)\b',value)
    age=re.search(r'\btuoi ket qua\b|\b(?:hoan thanh|completed?)\b[^?!.\n]{0,65}'
        r'\b(?:cach\s+\d+\s+nam|\d+\s+(?:nam truoc|years? ago))\b|'
        r'\b(?:da hoc|hoan thanh)\s+lau roi\b',value)
    return FOCUS if recognition and course and age else ''
