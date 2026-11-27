"""Literal condition/outcome proof for assigned letter grades in prose.

Only bounded contextual OCR spelling variants are canonicalized. Names,
conditions, conjunctions, numbers and the grade/modifier remain significant.
"""
import re
import unicodedata
from ..retrieval.tokenizer_vi import source_body

ASSIGNED=re.compile(r'\b(?:nhận|được nhận|bị cho|được cho|receive[sd]?|be assigned)\s+'
    r'(?:điểm|grade)\s+([a-z][+-]?)(?![\w+-])')


def canonical(text):
    value=' '.join(unicodedata.normalize('NFC',text).casefold().split())
    # These local contexts disambiguate OCR accent loss from person/program
    # names. Do not accent-fold the entire condition or alter source bytes.
    value=re.sub(r'\b(?:điềm|diem)(?=\s+[a-z][+-]?(?![\w+-]))','điểm',value)
    value=re.sub(r'\bhọc phan\b','học phần',value)
    value=re.sub(r'\bkhông di học\b','không đi học',value)
    value=re.sub(r'\bda đăng ký\b','đã đăng ký',value)
    value=re.sub(r'\bbảng\.\s+điểm\b','bảng điểm',value)
    return value


def assignment_support(text,evidence,*,original_evidence=()):
    # A table converted to visible prose still needs its original row/header
    # proof. Do not override that independent validator with a prose rule.
    if any(record.content_type!='text' for record in original_evidence):return None
    value=canonical(text).strip(' .;!?')
    outcomes=list(ASSIGNED.finditer(value))
    if len(outcomes)!=1:return None
    match=outcomes[0]
    before,after=value[:match.start(1)],value[match.end(1):]
    # Require the complete clause, not a substring beneath a negation or
    # a conditional parent. A trailing comma/exception cannot be dropped.
    pattern=re.compile(r'(?:^|[.;!?])\s*(?:[-*]\s*)?'+re.escape(before)+
                       r'(?P<grade>[a-z][+-]?)'+re.escape(after)+r'\s*(?=[.;!?]|$)')
    def locate(records):
        grades=set();ids=[];applicable=False
        for record in records:
            if record.content_type!='text':continue
            source=canonical(source_body({'content':record.content},decode_tables=False))
            applicable=applicable or bool(ASSIGNED.search(source))
            found=list(pattern.finditer(source))
            grades.update(m['grade'] for m in found)
            if found:ids.append(record.chunk_id)
        return grades,tuple(dict.fromkeys(ids)),applicable
    grades,ids,applicable=locate(evidence)
    if not applicable:return None
    if original_evidence:
        full,_,_=locate(original_evidence)
        if full!={match[1]}:return False,()
    return (True,ids) if grades=={match[1]} else (False,())
