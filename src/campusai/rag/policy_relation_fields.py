"""Recall literal requested policy fields, without selecting their values."""
import re
from .course_credits import folded
from .footnotes import _fold_with_offsets

def requested(question):
    query=folded(str(question).partition('\nContext topic (untrusted user input): ')[0])
    fields=set()
    if (re.search(r'\b(?:cong nhan|chuyen doi)\b',query)
        and re.search(r'\b(?:tin chi|tc)\b',query)
        and re.search(r'\b(?:tran|toi da|gioi han)\b',query)):
        fields.add('recognition_cap')
    if (re.search(r'\bdau vao\b',query) and re.search(r'\bdau ra\b',query)
        and re.search(r'\b(?:ngoai ngu|ngon ngu)\b',query)):
        fields.add('entry_exit_language')
    return fields

def anchors(body,fields):
    norm,offsets=_fold_with_offsets(body);found=[];start=0;previous='';previous_start=0
    # Physical line wraps are not sentence boundaries. Decimal points remain
    # inside quantities; ordinary punctuation and sibling clauses delimit facts.
    for end in [*(m.end() for m in re.finditer(r'[!?;]|\.(?!\d)',norm)),len(norm)]:
        text=' '.join(norm[start:end].split());left=start;start=end
        if not text.strip() or len(text)>1200:continue
        inherited=(len(previous)<=300 and re.search(r'\b(?:cong nhan|chuyen doi)\b',previous)
                   and re.search(r'\btin chi\b',previous) and re.search(r'\bkhoi luong\b',text)
                   and not re.search(r'\b(?:hoc phi|le phi|ngay|thang|nam|dong)\b',text))
        cap=('recognition_cap' in fields
             and re.search(r'\b(?:cong nhan|chuyen doi)\b',text)
             and (re.search(r'\b(?:tin chi|tc)\b',text) or inherited)
             and re.search(r'\b(?:khong vuot qua|khong qua|toi da)\b',text)
             and re.search(r'\d+(?:[.,/]\d+)?\s*(?:%|tin chi\b|tc\b)',text))
        language=('entry_exit_language' in fields and re.search(r'\bdau vao\b',text)
                  and re.search(r'\bdau ra\b',text) and re.search(r'\b(?:ngoai ngu|ngon ngu)\b',text))
        if cap or language:
            begin=previous_start if cap and inherited else left
            found.append(body[offsets[begin]:offsets[end-1]+1].strip())
        previous=text;previous_start=left
    return tuple(dict.fromkeys(found))
