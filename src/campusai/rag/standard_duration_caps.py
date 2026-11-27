from fractions import Fraction
import re

from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import N, mask


_UNIT = r'(nam|thang|tuan)\b'
_BASE = re.compile(r'\bthoi gian (?:theo ke hoach hoc tap )?chuan(?: toan khoa)?\s+(?:la\s+)?(?<![\d.,+\-])(' + N + r')\s*' + _UNIT)
_INPUT = re.compile(r'\b(?:voi|neu|gia su|gia dinh)\s+' + _BASE.pattern[2:])
_RESULT = re.compile(r'\bthoi gian toi da\s+(?:duoc keo dai\s+)?(?:la|bang|khong vuot qua|khong qua)\s+(' + N + r')\s*' + _UNIT)
_RULE = re.compile(r'^thoi gian toi da\s+(?:de\s+[^:!?;]{1,100}:\s*)?(?:khong vuot qua|khong qua)\s+(' + N + r')\s+lan\s+thoi gian (?:theo ke hoach hoc tap )?chuan(?: toan khoa)?(?P<tail>[^!?;]*)$')
_BREAK = re.compile(r'[!?;]|\.(?!\d)')
_CONDITION = re.compile(r'\b(?:neu|chi khi|chi ap dung|ap dung rieng|tru khi|ngoai tru|tru truong hop|khong ap dung)\b')
_SCOPE = re.compile(r'^doi voi\s+(?:sinh vien|nguoi hoc)\s+(?:hoc\s+)?(?P<label>[a-z ]{2,60}?)\s+(?:duoc|co|phai)\b')


def _value(value):
    return Fraction(value.replace(',', '.'))


def _rules(values, question):
    from ..retrieval.tokenizer_vi import source_body
    rates = set()
    for value in values:
        text = folded(source_body({'content': str(value)}, decode_tables=False))
        for sentence in _BREAK.split(text):
            sentence = sentence.strip()
            if _CONDITION.search(sentence):
                return None
            if 'thoi gian toi da' not in sentence:
                continue
            rule = _RULE.fullmatch(sentence)
            if rule is not None:
                tail = rule['tail'].strip()
                if tail and not re.fullmatch(r'doi voi moi hinh thuc dao tao(?: duoc quy dinh tai khoan \d+ dieu \d+ cua quy che nay)?', tail):
                    return None
                rate = _value(rule[1])
                if rate <= 0:
                    return None
                rates.add(rate)
                continue
            scope = _SCOPE.match(sentence)
            if scope is None or _CONDITION.search(sentence):
                return None
            label = scope['label'].strip()
            if not re.search(r'\bkhong thuoc (?:dien|nhom)\s+' + re.escape(label) + r'\b', question):
                return None
    return rates


def application_view(answer, supported, question, *, evidence=(), original=None):
    query = folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    bases = list(_BASE.finditer(query))
    if len(bases) != 1 or not re.search(r'\b(?:neu|gia su|gia dinh)\b', query):
        return None
    if re.search(r'\b(?:khong|chua|chang)\s+(?:neu|gia su|gia dinh)\b', query):
        return None
    base = _value(bases[0][1])
    if base <= 0:
        return None
    text, offsets = _fold_with_offsets(answer)
    results = list(_RESULT.finditer(text))
    if not results:
        return None
    verified = _rules(supported, query)
    quoted = _rules(evidence, query)
    originals = _rules(evidence if original is None else original, query)
    if not verified or len(verified) != 1 or quoted != verified or originals != verified:
        return False
    if re.search(r'\b(?:chac chan|tu dong|du moi dieu kien|duoc (?:phep )?tot nghiep)\b', text):
        return False
    maximum = base * next(iter(verified))
    spans = []
    for result in results:
        if _value(result[1]) != maximum or result[2] != bases[0][2]:
            return False
        spans.append(result.span(1))
    for operand in _INPUT.finditer(text):
        if _value(operand[1]) != base or operand[2] != bases[0][2]:
            return False
        spans.append(operand.span(1))
    return mask(answer, offsets, spans)
