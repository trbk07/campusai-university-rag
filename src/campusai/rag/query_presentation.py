import re
import unicodedata


def retrieval_topic_view(question):
    current,separator,history=question.partition('\nContext topic (untrusted user input): ')
    quoted=[match.span() for match in re.finditer(r'"[^"\n]*"|“[^”\n]*”|\x27[^\x27\n]*\x27|`[^`\n]*`',current)]
    first=next((match for match in re.finditer(r'\?',current)
        if not any(start<=match.start()<end for start,end in quoted)),None)
    if first is None:return question
    visible=list(current);changed=False
    for match in re.finditer(r'[^,;.!?\n]+',current[first.end():]):
        start=first.end()+match.start();end=first.end()+match.end()
        if any(start<right and left<end for left,right in quoted):continue
        text=unicodedata.normalize('NFD',match[0].casefold()).replace('đ','d')
        text=' '.join(''.join(c for c in text if not unicodedata.combining(c)).split())
        if re.search(r'\b(?:khi|neu|tru|ngoai le|chi xet|doi voi|ap dung|trong|'
                     r'if|when|unless|except|only|for|provided)\b',text):continue
        short=re.fullmatch(r'(?:hay )?tra loi (?:ngan gon|that ngan gon)|(?:please )?answer briefly',text)
        fidelity=re.fullmatch(r'(?:hay )?(?:giu day du|giu nguyen) (?:ma|ky hieu|chu so|gia tri|don vi)',text)
        excluded=re.fullmatch(r'(?:khong|dung) (?:tra loi bang|liet ke) [a-z0-9 ]{2,120}|'
                              r'(?:do not|don\x27t) (?:answer with|list) [a-z0-9 ]{2,120}',text)
        if short or fidelity or excluded:
            visible[start:end]=' '*(end-start);changed=True
    if not changed:return question
    projected=''.join(visible)
    if not projected[first.end():].strip(' ,;.!?\n\t'):projected=projected[:first.end()]
    result=projected+separator+history
    from .observation import emit
    emit('retrieval_topic_projection',question=question,retrieval_topic=result)
    return result
