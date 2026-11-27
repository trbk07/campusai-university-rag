from fractions import Fraction
import re

from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import N, mask


_BREAK = re.compile(r'[!?;]|\.(?!\d)')
_CONDITION = re.compile(r'\b(?:neu|tru khi|ngoai tru|khong dai hon|chi khi)\b')
_HEADER = re.compile(r'\bthoi gian (?:theo ke hoach hoc tap )?chuan(?: toan khoa)? doi voi hinh thuc dao tao (?P<mode>[a-z ]{2,60}):\s*')
_ENTRY = re.compile(r'(' + N + r')\s*(nam|thang|tuan)\s+doi voi\s+(.+?)(?=;|\s+va\s+' + N + r'\s*(?:nam|thang|tuan)\b|\.(?!\d)|$)')
_RULE = re.compile(r'\bthoi gian (?:theo ke hoach hoc tap )?chuan(?: toan khoa)? doi voi hinh thuc dao tao '
                   r'(?P<target>[a-z ]{2,60}?) dai hon (?:toi thieu|it nhat)\s+(?P<rate>' + N + r')\s*%\s+so voi hinh thuc dao tao '
                   r'(?P<base>[a-z ]{2,60}?) cua cung chuong trinh dao tao\b')
_EXPRESSION = re.compile(r'(?<![\w.,])(?P<base>' + N + r')\s*(?:(?P<base_unit>nam|thang|tuan)\s*)?(?:nhan(?: voi)?|×|\*|x)\s*(?P<factor>' + N + r')\s*(?:bang|=)\s*(?P<result>' + N + r')\s*(?P<unit>nam|thang|tuan)\b')
_PENDING = re.compile(r'(?<![\w.,])(?P<base>' + N + r')\s*(?P<unit>nam|thang|tuan)\s*(?:nhan(?: voi)?|×|\*|x)\s*(?P<factor>' + N + r')(?!\w|[.,]\d)(?!(?:\s*)(?:bang|=))')
_AMOUNT = re.compile(r'(?<![\w.,])(' + N + r')\s*(nam|thang|tuan)\b')
_BOUND = re.compile(r'\b(?:toi thieu|it nhat|thap nhat)\b')


def _number(value):
    return Fraction(value.replace(',', '.'))


def _body(value):
    from ..retrieval.tokenizer_vi import source_body
    return ' '.join(folded(source_body({'content': str(value)}, decode_tables=False)).split())


def _catalog(values):
    bases = set()
    rules = set()
    for value in values:
        text = _body(value)
        for header in _HEADER.finditer(text):
            end = next((m.start() for m in re.finditer(r'\.(?!\d)|[!?]', text[header.end():])), len(text) - header.end()) + header.end()
            segment = text[header.end():end]
            if _CONDITION.search(text[max(0, header.start()-100):end]):
                return None
            for entry in _ENTRY.finditer(segment):
                label = entry[3].strip(' ,:')
                if _CONDITION.search(label):
                    return None
                bases.add((header['mode'].strip(), _number(entry[1]), entry[2], label))
        for rule in _RULE.finditer(text):
            start = max((m.end() for m in _BREAK.finditer(text, 0, rule.start())), default=0)
            if _CONDITION.search(text[start:rule.end()]):
                return None
            rules.add((rule['target'].strip(), rule['base'].strip(), _number(rule['rate'])))
    by_label = {}
    for mode, value, unit, label in bases:
        by_label.setdefault((mode, label), set()).add((value, unit))
    if any(len(values) != 1 for values in by_label.values()):
        return None
    return bases, rules


def _label_present(label, text):
    return bool(re.search(r'(?<!\w)' + re.escape(label) + r'(?!\w)', text))


def _role(label):
    return re.sub(r'^(?:cac\s+)?nganh(?:\s+dao tao)?\s+', '', label)


def _requested(bases, query):
    return {entry[3] for entry in bases if _label_present(_role(entry[3]),query)}


def _proof(supported,evidence,original,query):
    verified=_catalog(supported);quoted=_catalog(evidence)
    originals=_catalog(evidence if original is None else original)
    if not verified or not quoted or not originals:return None
    bases,rules=verified
    bases=set(bases)
    for value in supported:
        body=_body(value).strip(' .;')
        fragments=list(_ENTRY.finditer(body))
        if not fragments or fragments[0].start()!=0 or fragments[-1].end()!=len(body):continue
        if any(re.fullmatch(r'\s*(?:;|va)\s*',body[a.end():b.start()]) is None
                for a,b in zip(fragments,fragments[1:])):continue
        candidates=[{entry for entry in quoted[0] & originals[0]
            if entry[1]==_number(fragment[1]) and entry[2]==fragment[2] and entry[3]==fragment[3].strip(' ,:')}
            for fragment in fragments]
        if all(len(entries)==1 for entries in candidates):
            for entries in candidates:bases.update(entries)
    verified=bases,rules
    if not bases or len(rules)!=1 or rules!=quoted[1] or rules!=originals[1]:return None
    requested=_requested(originals[0],query)
    if requested:
        relevant=lambda catalog:{entry for entry in catalog[0] if entry[3] in requested}
        if not relevant(verified) or relevant(verified)!=relevant(quoted) or relevant(verified)!=relevant(originals):return None
    elif verified!=quoted or verified!=originals:return None
    return bases & quoted[0] & originals[0],rules,requested


def _binding(text, expression, bases, base_mode, requested):
    start=max((m.end() for m in _BREAK.finditer(text,0,expression.start())),default=0)
    prefix=text[start:expression.start()]
    mentions=[(m.start(),entry) for entry in bases if entry[0]==base_mode
        for m in re.finditer(r'(?<!\w)'+re.escape(_role(entry[3]))+r'(?!\w)',prefix)]
    if mentions:
        last=max(position for position,entry in mentions)
        candidates={entry for position,entry in mentions if position==last}
    else:
        if re.search(r'\b(?:cho|doi voi)\s+(?:cac\s+)?nganh\b',prefix):return None
        candidates=set()
        for entry in bases:
            if entry[0]!=base_mode or requested and entry[3] not in requested:continue
            for amount in _AMOUNT.finditer(text,0,expression.start()):
                left=max((m.end() for m in _BREAK.finditer(text,0,amount.start())),default=0)
                before=text[left:amount.start()]
                if (_number(amount[1])==entry[1] and amount[2]==entry[2]
                        and _label_present(_role(entry[3]),before) and _label_present(base_mode,before)):
                    candidates.add(entry)
    if len(candidates)!=1:return None
    entry=next(iter(candidates))
    if entry[1]!=_number(expression['base']) or entry[2]!=expression['unit']:return None
    return entry


def _decimal(value):
    denominator=value.denominator;twos=fives=0
    while denominator%2==0:denominator//=2;twos+=1
    while denominator%5==0:denominator//=5;fives+=1
    if denominator!=1:return None
    scale=max(twos,fives)
    integer=value.numerator*(2**(scale-twos))*(5**(scale-fives))
    if not scale:return str(integer)
    digits=str(integer).zfill(scale+1)
    return (digits[:-scale]+','+digits[-scale:]).rstrip('0').rstrip(',')


def complete_application(answer,supported,question,*,evidence=(),original=None,language='vi'):
    if not language.casefold().startswith('vi'):return None
    query=' '.join(folded(str(question or '')).split())
    if not re.search(r'\b(?:tinh|phep nhan|moc thap nhat)\b',query):return None
    text,offsets=_fold_with_offsets(answer)
    pending=list(_PENDING.finditer(text))
    if not pending:return None
    proof=_proof(supported,evidence,original,query)
    if not proof:return None
    bases,rules,requested=proof
    target,base_mode,rate=next(iter(rules))
    if rate<=0 or target==base_mode or not _label_present(target,query):return None
    if not requested:return None
    replacements=[]
    for expression in pending:
        entry=_binding(text,expression,bases,base_mode,requested)
        if entry is None or _number(expression['factor'])!=1+rate/100:return None
        product=_decimal(entry[1]*(1+rate/100))
        if product is None:return None
        end=offsets[expression.end()-1]+1
        unit=answer[offsets[expression.start('unit')]:offsets[expression.end('unit')-1]+1]
        replacements.append((end,' bằng '+product+' '+unit))
    completed=answer
    for end,suffix in reversed(replacements):completed=completed[:end]+suffix+completed[end:]
    if len(completed)>6000:return None
    checked=application_view(completed,supported,question,evidence=evidence,original=original)
    return completed if isinstance(checked,str) else None


def application_view(answer, supported, question, *, evidence=(), original=None):
    text, offsets = _fold_with_offsets(answer)
    expressions = list(_EXPRESSION.finditer(text))
    if not expressions:
        return None
    query = ' '.join(folded(str(question or '')).split())
    proof=_proof(supported,evidence,original,query)
    if not proof:return None
    bases,rules,requested=proof
    target, base_mode, rate = next(iter(rules))
    if rate <= 0 or target == base_mode or not _label_present(target, query):
        return False
    if re.search(r'\b(?:toi da|cao nhat|chinh xac|chac chan|tu dong|du moi dieu kien)\b', text):
        return False
    spans = []
    applied=set()
    for expression in expressions:
        base = _number(expression['base'])
        factor = _number(expression['factor'])
        result = _number(expression['result'])
        unit = expression['unit']
        start = max((m.end() for m in _BREAK.finditer(text, 0, expression.start())), default=0)
        end = next((m.start() for m in _BREAK.finditer(text, expression.end())), len(text))
        clause = text[start:end]
        modes=[(m.start(),mode) for mode in (target,base_mode)
            for m in re.finditer(r'(?<!\w)'+re.escape(mode)+r'(?!\w)',text[:expression.start()])
            if not re.search(r'\bso voi(?: hinh thuc)?(?: dao tao)?\s*$',text[:m.start()])]
        if not _BOUND.search(clause) or not _label_present(target,clause) and (not modes or max(modes)[1]!=target):
            return False
        if factor != 1 + rate / 100 or result != base * factor or expression['base_unit'] not in (None,unit):
            return False
        entry=_binding(text,expression,bases,base_mode,requested)
        if entry is None:
            return False
        applied.add(entry[3])
        spans.extend(expression.span(name) for name in ('base', 'factor', 'result'))
    if requested and requested!=applied:return False
    return mask(answer, offsets, spans)
