"""Bind literal symbolic comparisons without evaluating or rearranging algebra."""
from decimal import Decimal
import re
from .footnotes import _fold_with_offsets

_N=r'\d{1,12}(?:[.,]\d{1,6})?'
_V=r'(?:[A-Z]{2,6}|[A-Za-z])(?:_\d{1,3})?'
_TERM=r'(?:[+\-]?'+_N+r'(?:\s*'+_V+r')?|[+\-]?'+_V+r')'
_BIN=r'(?:\*\*|[+\-*/^])'
_INNER=_TERM+r'(?:\s*'+_BIN+r'\s*'+_TERM+r'){0,5}'
_ATOM=r'(?:[A-Za-z]{2,12}\('+_INNER+r'\)|\('+_INNER+r'\)|'+_TERM+r')'
_EXPR=_ATOM+r'(?:\s*'+_BIN+r'\s*'+_ATOM+r'){0,5}'
_OP=r'(?:<==|>==|≤=|≥=|<<|>>|<=|>=|≤|≥|<|>)'
_CHAIN=re.compile(r'(?<![\w.,])'+_EXPR+r'(?:\s*'+_OP+r'\s*'+_EXPR+r'){1,8}(?!\w|[.,]\d)')
_SPLIT=re.compile(_OP)
_REVERSE={'<':'>','>':'<','≤':'≥','≥':'≤'}


def _view(text):
    for old,new in [('&le;','≤'),('&ge;','≥'),('&lt;','<'),('&gt;','>'),('−','-')]:text=text.replace(old,new)
    text=re.sub(r'\*\*([^*\n]{1,256})\*\*',r'\1',text)
    return re.sub(r'`([^`\n]{1,256})`',r'\1',text)


def _expression(value):
    value=re.sub(r'\s+','',value)
    value=re.sub(r'(?<![\w.])'+_N,lambda m:format(Decimal(m[0].replace(',','.')).normalize(),'f'),value)
    while value.startswith('(') and value.endswith(')'):
        depth=0;whole=True
        for i,char in enumerate(value):
            depth+=(char=='(')-(char==')')
            if depth==0 and i<len(value)-1:whole=False;break
        if not whole or depth:return value
        value=value[1:-1]
    return value


def _chains(text):
    text=_view(str(text));found=[]
    if len(text)>40000:return None
    for match in _CHAIN.finditer(text):
        # Do not match the tail of a larger, unsupported arithmetic operand.
        if re.search(r'[*+/^]\s*$',text[:match.start()]):continue
        terms=tuple(_expression(part) for part in _SPLIT.split(match[0]))
        if not any(re.search('[A-Za-z]',term) for term in terms):continue
        operators=tuple({'<=':'≤','>=':'≥'}.get(op,op) for op in _SPLIT.findall(match[0]))
        found.append((terms,operators,match.span()))
        if len(found)>64:return None
    return found


def _bound(chain,available):
    terms,operators,_=chain
    for source_terms,source_ops,_ in available:
        orientations=[(source_terms,source_ops)]
        if all(op in _REVERSE for op in source_ops):
            orientations.append((source_terms[::-1],tuple(_REVERSE[op] for op in source_ops[::-1])))
        for values,ops in orientations:
            for start in range(len(values)-len(terms)+1):
                if values[start:start+len(terms)]==terms and ops[start:start+len(operators)]==operators:return True
    return False


def relations_bound(text,sources):
    """Each chain needs one contiguous source chain; unrelated rows cannot join."""
    requested=_chains(text)
    if requested is None:return False
    if not requested:return True  # Other numeric/semantic validators still run.
    available=[]
    for source in sources:
        chains=_chains(source)
        if chains is not None:available.extend(chains)
    return all(_bound(chain,available) for chain in requested)


def single_chain_conflict(text,source):
    """One asserted condition cannot cite another condition on the same terms.

    A multi-rule comparison is handled by its individual claims/owner scopes,
    rather than treating the requested difference itself as a contradiction.
    """
    requested=_chains(text)
    if requested is None or len(requested)!=1:return False
    available=_chains(source)
    if available is None:return True
    if _bound(requested[0],available):return False
    terms=requested[0][0]
    return any(values==terms or values[::-1]==terms for values,_operators,_span in available)


def comparison_view(text):
    """Validation-only decimal/operator spelling; source quotes stay literal."""
    text=_view(text);chains=_chains(text)
    if chains is None:return text
    for terms,operators,(start,end) in reversed(chains):
        canonical=''.join(term+(operators[i] if i<len(operators) else '') for i,term in enumerate(terms))
        text=text[:start]+canonical+text[end:]
    return text


def folded_offsets(text):
    """The existing owner's folded view plus offsets into case-sensitive prose."""
    value,offsets=_fold_with_offsets(text);words=list(re.finditer(r'\S+',value));positions=[]
    for index,word in enumerate(words):
        if index:positions.append(offsets[word.start()-1])
        positions.extend(offsets[word.start():word.end()])
    return ' '.join(word[0] for word in words),positions
