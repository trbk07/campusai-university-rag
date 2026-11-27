"""Exact hypothetical term-workload arithmetic, closed to one cited source.

Only typed operand/result occurrences are masked for later presentation checks.
The policy claims, source citations and all other visible facts still validate.
"""
from fractions import Fraction
import re

from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import N, mask

UNIT=r'(?:tin chi|tc|credits?)\b'
AMOUNT=re.compile(r'(?<![\d.,+\-])('+N+r')\s*'+UNIT)
BASE=re.compile(r'\bkhoi luong trung binh(?:\s+mot hoc ky)?\s+theo ke hoach(?:\s+hoc tap)?\s+chuan\s+(?:la\s*)?('+N+r')\s*'+UNIT)
PROPOSED=re.compile(r'(?<![\w.,+\-])('+N+r')\s*'+UNIT+r'\s+(?:co\s+)?vuot\s+(?:qua\s+)?tran\b')
DENOMINATOR=r'khoi luong trung binh mot hoc ky theo ke hoach hoc tap chuan'
LOWER=re.compile(r'\bkhoi luong(?: dang ky)? toi thieu khong it hon\s+(\d{1,6})\s*/\s*(\d{1,6})\s+'+DENOMINATOR)
UPPER=re.compile(r'\bkhoi luong toi da khong vuot qua\s+(\d{1,6})\s*/\s*(\d{1,6})\s+'+DENOMINATOR)
INTERVAL=re.compile(r'\b(?:khoang (?:tin chi dang ky|dang ky tin chi)|khoi luong(?: tin chi)? dang ky)'
    r'\s+(?:la\s+)?(?:tu\s+)?('+N+r')\s*(?:'+UNIT+r'\s*)?(?:den|toi)\s+('+N+r')\s*'+UNIT)
MIN_VALUE=re.compile(r'\btoi thieu\s+(?:la\s+)?('+N+r')\s*'+UNIT)
MAX_VALUE=re.compile(r'\btoi da\s+(?:la\s+)?('+N+r')\s*'+UNIT)
COMPARISON=re.compile(r'(?<![\w.,+\-])('+N+r')\s*'+UNIT+
    r'(?:\s*,\s*(?:so luong nay|muc nay))?\s+(?:la\s+)?(?P<negative>khong\s+)?(?:da\s+)?vuot\s+(?:qua\s+)?tran\b')


def _compact(value):
    return ' '.join(folded(str(value)).split())


def _number(value):
    return Fraction(value.replace(',','.'))


def _pair(texts):
    lower=set();upper=set()
    for value in texts:
        text=_compact(value)
        # An absolute/different-denominator competing bound cannot disappear
        # merely because another bound uses the recognized fractional syntax.
        if len(re.findall(r'\bkhoi luong toi da\b',text))!=len(list(UPPER.finditer(text))):return None
        for pattern,found in [(LOWER,lower),(UPPER,upper)]:
            for match in pattern.finditer(text):
                a,b=map(int,match.groups())
                if not b or not a:return None
                found.add(Fraction(a,b))
    if len(lower)!=1 or len(upper)!=1:return None
    low,high=next(iter(lower)),next(iter(upper))
    return (low,high) if 0<low<=high else None


def _premise(question):
    text=_compact(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    if not re.search(r'\bgia (?:su|dinh)\b',text):return None
    if re.search(r'\b(?:khong|chua|chang)\s+gia (?:su|dinh)\b',text):return None
    if not re.search(r'\b(?:hoc )?ky chinh\b',text):return None
    if not re.search(r'\bkhong phai (?:hoc )?ky cuoi\b',text):return None
    if not re.search(r'\bkhong thuoc ngoai le toi thieu\b',text):return None
    # These two course categories are user-facing aliases, not school/source rules.
    exclusions=re.search(r'\bkhong tinh\s+([^.!?;]{1,140})',text)
    if exclusions is None:return None
    excluded=exclusions[1]
    if not re.search(r'\b(?:gdtc|giao duc the chat)\b',excluded):return None
    if not re.search(r'\b(?:gdqp(?:\s*[-–]\s*an)?|giao duc quoc phong(?: va an ninh)?)\b',excluded):return None
    bases=list(BASE.finditer(text));proposals=list(PROPOSED.finditer(text))
    if len(bases)!=1 or len(proposals)!=1:return None
    # Users may omit the space in "là24". Only the two typed operand spans
    # count; another unbound credit quantity or identifier still rejects.
    if {m.span(1) for m in AMOUNT.finditer(text)}!={bases[0].span(1),proposals[0].span(1)}:return None
    base,proposal=_number(bases[0][1]),_number(proposals[0][1])
    if base<=0 or proposal<0:return None
    return base,proposal


def _plan(question,supported,evidence,original):
    premise=_premise(question)
    if premise is None:return None
    verified=_pair(supported)
    if verified is None or _pair(evidence)!=verified or _pair(original)!=verified:return False
    # All source-bound clauses must be visible, and the complete originals may
    # veto omitted conditions or a competing policy. Never join two PDFs here.
    original_text=' '.join(_compact(value) for value in original)
    first_lower=LOWER.search(original_text)
    if first_lower and re.search(r'\b(?:doi voi|chi ap dung|neu|chi khi|tru khi)\b',original_text[:first_lower.start()]):return False
    if not re.search(r'\bhoc ky chinh\b',original_text):return False
    if re.search(r'\b(?:neu|tru khi|chi khi|duoc chap thuan rieng)\b',original_text):return False
    if not re.search(r'\bkhong tinh hoc ky cuoi khoa\b',original_text):return False
    if not re.search(r'\bkhong bao gom cac hoc phan giao duc the chat,? giao duc quoc phong va an ninh\b',original_text):return False
    base,proposal=premise
    low,high=verified
    return base,proposal,base*low,base*high


def application_view(answer,supported,question,*,evidence=(),original=()):
    """Check an already written calculation, never invent or rewrite its answer.

    Scope is explicit ordinary-main-term hypotheses with both inclusive source
    ratios and resolved final-term/minimum/course exclusions. Unrecognized prose
    retains ordinary validation; no numeric value is globally whitelisted.
    """
    if _premise(question) is None:return None
    text,offsets=_fold_with_offsets(answer)
    intervals=list(INTERVAL.finditer(text))
    minimums=list(MIN_VALUE.finditer(text));maximums=list(MAX_VALUE.finditer(text))
    if not intervals and not(minimums and maximums):return None
    plan=_plan(question,supported,evidence,original)
    if plan is None or plan is False:return plan
    base,proposal,lower,upper=plan
    if len(intervals)>1 or len(minimums)>1 or len(maximums)>1:return False
    spans=[]
    for interval in intervals:
        if (_number(interval[1]),_number(interval[2]))!=(lower,upper):return False
        spans.extend([interval.span(1),interval.span(2)])
    for bounds,value in [(minimums,lower),(maximums,upper)]:
        for bound in bounds:
            if _number(bound[1])!=value:return False
            spans.append(bound.span(1))
    if re.search(r'\b(?:chac chan|tu dong|du moi dieu kien|duoc phep dang ky|duoc dang ky)\b',text):return False
    comparisons=list(COMPARISON.finditer(text))
    if len(comparisons)!=1:return False
    comparison=comparisons[0]
    if _number(comparison[1])!=proposal:return False
    if bool(comparison['negative'])==(proposal>upper):return False
    spans.append(comparison.span(1))
    for match in BASE.finditer(text):
        if _number(match[1])!=base:return False
        spans.append(match.span(1))
    return mask(answer,offsets,spans)
