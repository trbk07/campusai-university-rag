"""Select repeated literal clauses only through their printed parent scope."""
import re
from .course_credits import folded

_PARENT=re.compile(r'(?m)^[ \t]*(\d{1,3}(?:\.\d{1,3})*)[.)][ \t]+(?=\S)')
_ITEM=re.compile(r'(?mi)^[ \t]*[a-zđ][.)][ \t]+')
_LOCATOR=re.compile(r'\b(?:subsection|paragraph|khoan|muc)\s+(\d{1,3}(?:\.\d{1,3})*)\b')
_STOP=set('the a an for and or of to in on at with if when must following conditions condition '
    'la va hay hoac cua cho voi tai khi neu cac mot nhung theo duoc phai sau dieu kien'.split())


def _features(text):
    words=re.findall(r'[a-z0-9]+',folded(text));features=set()
    for size in (1,2,3):
        for start in range(len(words)-size+1):
            gram=words[start:start+size]
            if not any(word not in _STOP and word.isalpha() and len(word)>=2 for word in gram):continue
            if size==1 and (len(gram[0])<4 or gram[0] in _STOP):continue
            features.add(tuple(gram))
    return features


def repeated_scope_quote(source,texts,question,claim_spans,exception_end):
    """Return (handled, quote); ambiguous repeated parents fail closed.

    This locates literal source text, not semantic truth. It does not infer
    aliases, borrow another chunk or choose the first repeated condition.
    """
    if not texts or len(source)>40000:return False,None
    parents=list(_PARENT.finditer(source));scopes={};groups=[]
    for text in texts:
        candidates=claim_spans(source,text)
        if not candidates:return False,None
        group=[]
        for span in candidates:
            previous=[parent for parent in parents if parent.end()<=span[0]]
            if not previous:return False,None
            parent=previous[-1]
            first_item=_ITEM.search(source,parent.end(),span[0]+1)
            if first_item is None:return False,None
            heading=source[parent.end():first_item.start()].strip()
            if not heading or len(heading)>1200:return False,None
            scopes[parent.start()]=(parent[1],heading)
            group.append((span,parent.start()))
        groups.append(group)
    if not any(len({parent for span,parent in group})>1 for group in groups):return False,None
    features={key:_features(heading) for key,(_number,heading) in scopes.items()}
    # Words already in the repeated condition describe that condition, not
    # a different parent (e.g. a year/cohort word also in a broad heading).
    repeated_words=set().union(*(_features(text) for text,group in zip(texts,groups)
        if len({parent for span,parent in group})>1))
    query=_features(question)-repeated_words
    locators=set(_LOCATOR.findall(folded(question)))
    anchors=[group[0][0] for group in groups if len(group)==1]
    selections=[]
    for group in groups:
        options={parent for span,parent in group}
        if len(options)==1:
            chosen=next(iter(options))
        else:
            named=[]
            for parent in options:
                others=set().union(*(features[other] for other in options if other!=parent))
                if query & (features[parent]-others):named.append(parent)
            located=[parent for parent in options if scopes[parent][0] in locators]
            if locators:
                if len(located)!=1 or (named and named!=located):return True,None
                chosen=located[0]
            elif len(named)==1:chosen=named[0]
            elif not named and anchors:
                # Retain an already jointly identified contiguous passage:
                # the interval spanning the unique other claims must contain
                # exactly one occurrence of every repeated claim. No nearest
                # branch fallback is allowed without those literal anchors.
                joint=[]
                for span,parent in group:
                    low=min([span[0],*[anchor[0] for anchor in anchors]])
                    high=max([span[1],*[anchor[1] for anchor in anchors]])
                    if all(sum(low<=candidate[0] and candidate[1]<=high for candidate,_p in other)==1 for other in groups):
                        joint.append(parent)
                if len(joint)!=1:return True,None
                chosen=joint[0]
            else:return True,None
        selected=[span for span,parent in group if parent==chosen]
        if len(selected)!=1:return True,None
        selections.append((selected[0],chosen))
    left=min(parent for span,parent in selections)
    end=max(span[1] for span,parent in selections)
    stop=re.search(r'[;.!?](?:\s+|$)',source[end:])
    right=end+(stop.end() if stop else len(source)-end)
    right=exception_end(source,right,source[left:right])
    quote=source[left:right].strip()
    return True,quote if len(quote)<=1200 else None
