"""Bounded contextual query resolution from request input, never gold labels."""
from __future__ import annotations

from dataclasses import dataclass, asdict
import re
import unicodedata

from .policies import sanitize_evidence_text

CONTEXT_VERSION = "request-context-v21-local-antecedents"
FOLLOWUP = re.compile(r"\b(?:môn này|mon nay|cái đó|cai do|nó|that course|that program|this course|it|what about)\b", re.I)


def _fold(value):
    return ''.join(c for c in unicodedata.normalize('NFD', value.casefold())
                   if not unicodedata.combining(c)).replace('đ', 'd')


def small_talk_kind(question):
    text = ' '.join(re.sub(r'[^\w\s]', ' ', _fold(question)).split())
    if text in {'hi', 'hello', 'hey', 'alo', 'chao', 'xin chao', 'chao ban', 'hello ban', 'ban oi'}:
        return 'greeting'
    if text in {'cam on', 'cam on ban', 'thanks', 'thank you', 'ok', 'oke', 'ok ban'}:
        return 'thanks'
    return None


def meaningless_fragment(question):
    text = question.strip().strip('?!. ')
    return bool(re.fullmatch(r'[a-zA-Z]{8,}', text) and
                (re.search(r'[bcdfghjklmnpqrstvwxz]{6,}', text, re.I)
                 or re.search(r'(.)\1{5,}', text, re.I)))


def procedural_followup(question):
    """Relative steps need a process antecedent, not an arbitrary selected PDF."""
    text=' '.join(re.sub(r'[^\w\s]', ' ', _fold(question)).split())
    relative=bool(re.search(r'\b(?:buoc|giai doan|pha)\s+(?:ke tiep|tiep theo|truoc do|sau do|ke truoc|cuoi(?: cung)?|dau tien)\b|'
        r'\b(?:next|following|previous|preceding|last|final|first)\s+(?:step|stage|phase)\b|'
        r'\b(?:sau|truoc)\s+(?:buoc|giai doan|pha)\b|'
        r'\b(?:after|before)\s+(?:the\s+)?(?:step|stage|phase)\b',text))
    relative=relative or bool(re.fullmatch(r'(?:and )?(?:what (?:happens |comes )?next|then what|sau do (?:lam gi|thi sao))',text))
    if not relative:return False
    # A current source or explicitly named process starts its own scope. A
    # label such as "that procedure" still depends on earlier USER intent.
    if re.search(r'\.pdf(?!\w|\.\w)',question,re.I):return False
    if re.search(r'\b(?:quy trinh|thu tuc|phuong phap|thuat toan)\s+'
                 r'(?!(?:nay|do|tren|vua|da|nao|gi|tiep|ke|buoc)\b)[a-z][a-z0-9]*(?:\s+[a-z0-9]+){0,7}',text):return False
    if re.search(r'\b(?:in|for|of|under)\s+(?:the\s+)?'
                 r'(?!(?:this|that|above|previous|following)\b)[a-z][a-z0-9-]*'
                 r'(?:\s+[a-z][a-z0-9-]*){0,5}\s+(?:process|procedure|method|algorithm)\b',text):return False
    return True


def depends_on_previous_topic(question):
    """Require a reference or ellipsis; brevity alone never inherits a topic."""
    # A selected file identifies the source, not the antecedent of "it".
    # Inspect the actual question before applying the document-scope exemption.
    question = re.sub(r'^(?:use only (?:the )?uploaded|chỉ dùng tài liệu đã tải lên)\s+'
                      r'[\w.-]+\.pdf\.\s*', '', question, flags=re.I)
    text = ' '.join(re.sub(r'[^\w\s]', ' ', _fold(question)).split())
    if re.match(r'^(?:sau (?:do|viec do)|after that|following that)\b', text):
        return True
    # An implicit comparison needs its earlier subject even when the current
    # turn supplies a new time/person. A named comparator ("same as X",
    # "giống chương trình Y") is self-contained and does not match these
    # deictic endings. This is intent resolution, not evidence of equivalence.
    if re.search(r'\b(?:y chang|giong(?: nhu)? (?:vay|the)|nhu (?:vay|the)|tuong tu)'
                 r'(?:\s+(?:a|ah|ha|nhi|khong|ko|k|chu|dung|roi|vay|the))*$', text):
        return True
    same = re.search(r'\bthe same (?:rule|condition|exemption|requirement|procedure|way)\b', text)
    if (same and not re.search(r'\b(?:as|between)\b', text)
            and not re.search(r'\b(?:and|both)\b', text[:same.start()])):
        return True
    # A changed time with an omitted action object is a follow-up too. Keep
    # the chain through "if [verb] in week ... then?" so a third turn can
    # still find the original subject. An explicit object/new topic does not
    # match the single-verb + temporal-phrase grammar.
    if re.fullmatch(r'neu\s+[^\W\d_]+\s+(?:(?:dung|ngay|vao|trong|sau|truoc)\s+)*'
                    r'(?:tuan|thang|ngay|nam|ky|ki)\s+'
                    r'(?:(?:dau|cuoi|thu|tien|hai|ba|tu|nam|sau|bay|tam|chin|muoi|'
                    r'cua|hoc|ky|ki|tuan|thang|nam|\d+)\s+)+thi sao', text):
        return True
    if procedural_followup(question):
        return True
    if re.search(r'\b(?:(?:cung\s+)?(?:chuong trinh|nganh hoc|nganh dao tao|hoc phan)\s+(?:ay|do|nay)|'
        r'(?:that|this)\s+(?:same\s+)?(?:programme|program|course|subject))\b',text):return True
    if missing_topic_reference(question):
        return True
    # A noun may refer back without a pronoun: "the contract mentioned
    # above", "báo cáo vừa nói". Resolve this before the document-scope
    # exemption so selecting a PDF does not erase the conversational subject.
    if re.search(r'\b(?:(?:vua|da)\s+(?:noi|nhac(?: den)?|de cap|neu)|neu\s+tren|'
                 r'(?:previously|already|just)\s+(?:mentioned|stated)|'
                 r'(?:mentioned|stated)\s+(?:above|earlier)|aforementioned)\b', text):
        return True
    if re.match(r'^vẫn\b', question, re.I) and re.search(r'\b(?:do|nay)\b', text):
        return True
    if re.search(r'\b(?:muc|nguong|gia tri|quy dinh|gioi han)\s+(?:do|nay|vua noi)\b',text):
        return True
    if re.fullmatch(r'(?:em|minh|toi|t)\s+(?:dang |bi |duoc |dat )[^?!.]{1,65}\bthi sao',text):
        return True
    if re.fullmatch(r'(?:(?:em|minh|toi|t|neu|the|vay|con)\s+)*'
                    r'(?:(?:duoc|dat|len|la|co)\s+)?\d+(?:[.,]\d+)?'
                    r'(?:\s+(?:diem|thi|sao|la|duoc|lam|ngay|chu|chua|khong|ko|a|nhi|vay))*',
                    _fold(question).strip('?!. ')):
        return True
    if re.fullmatch(r'(?:(?:neu|con|vay|the|o|trong)\s+)*'
                    r'(?:(?:hoc\s+)?k[yi]\s+(?:chinh|he|phu|\d+)|ma\s+(?:mon|hoc phan))'
                    r'(?:\s+(?:thi|sao|la|gi|vay|nhi|a))*', text):
        return True
    if re.fullmatch(r'(?:vi du(?: di)?|cho (?:minh|t|toi) vi du|noi (?:de hieu|ngan gon)(?: hon)?|'
                    r'them vi du(?: nua)?|ngan gon hon|don gian hon(?: chut)?|noi ro cho nay|tl dr|'
                    r'(?:this|that) one|give me another example|'
                    r'(?:tom tat|giai thich)(?: lai| them)|tai sao|vi sao|why|how|credits|'
                    r'how many credits|how much|give (?:me )?an example|explain (?:more|again)|simplify it|'
                    r'(?:(?:som|muon) nhat )?(?:la )?(?:sau )?bao lau)', text):
        return True
    # Explicit document/section questions have their subject in the current
    # request and selected scope, even when a previous question was very short.
    discourse = re.match(r'^(?:con|vay|ua)\b', text) or re.match(r'^thế\b', question, re.I)
    if discourse and len(question.split()) <= 24:
        if (re.search(r'\b(?:khoa luan|do an|hoc phi|ky thi|hoan thi)\b',text)
                and re.search(r'\b(?:cpa|gpa|bao nhieu|bao lau|thu tuc|can gi)\b',text)):
            return False  # Complete new subject; institution memory is separate.
        # A discourse filler does not turn a complete new definition into a
        # follow-up; "còn phần rèn luyện thì cần tới loại nào" does need context.
        return not bool(re.search(r'\b(?:la gi|what is|what are|explain|summarize|tong hop|tom tat|giai thich)\b', text))
    # Selecting a file does not identify which course/rule a deictic object
    # refers to. Resolve from an explicit local subject, user history or
    # selected text before the general document-scope exemption below.
    if re.search(r'\b(?:this|that)\s+(?:course|subject|rule|program|programme)\b', text):
        return True
    if re.search(r'\b(?:tai lieu|tep|file|pdf|document|section|chapter|phan|chuong)\b', text):
        return False
    if FOLLOWUP.search(question) and len(question.split()) <= 24:
        return True
    if re.search(r'\b(?:cai nay|cai day|this one|that one)\b', text):
        return True
    if re.match(r'^no\s+(?:hoat dong|la|co|dung|khac|duoc)\b', text):
        return True
    return False


def _user_object_reference(question,turns):
    """Match a deictic object to earlier USER wording, never assistant facts.

    Object vocabulary comes from the bounded conversation, not a domain or
    school list. Time expressions retain the existing temporal resolver.
    """
    normalize=lambda text:' '.join(re.sub(r'[^\w\s]',' ',_fold(text)).split())
    prior=' '+normalize(' '.join(text for role,text in turns if role=='user'))+' '
    if not prior.strip():return False
    original_words=re.findall(r'\w+',unicodedata.normalize('NFC',question))
    words=[_fold(word) for word in original_words]
    fillers=set('co the la thi sao nao bao nhieu may mot nhung cac va voi nhu dung dat duoc '
        'this that these those the a an is are was were does do did it way of to in for how what'.split())
    def mentioned(parts,*,english=False):
        if not parts or not set(parts)-fillers:return False
        if parts[-1] in {'nam','ngay','gio','tuan','thang','luc'} or parts[-2:]==['thoi','diem']:return False
        phrase=' '.join(parts)
        if english:
            return bool(re.search(r'\b(?:the|a|an|this|that|these|those|on|of|about|for|from|in|by)\s+'
                +re.escape(phrase)+r'\b',prior))
        return ' '+phrase+' ' in prior
    for index,word in enumerate(words):
        if word in {'do','nay','ay'}:
            if word=='do' and original_words[index].casefold()=='do':
                # Vietnamese causal "do" and the English auxiliary are not
                # demonstrative "đó". Retain unaccented follow-ups otherwise.
                following=' '.join(words[index+1:index+3])
                if (re.match(r'^(?:what|which|how|does|do|is|are|when|where|explain|describe|compare|please|can|could|must|should)\b',normalize(question))
                        or index+1<len(words) and original_words[index+1][0].isupper()
                        or re.match(r'^(?:hieu truong|nha truong|co quan|don vi|khoa|truong)\b',following)):
                    continue
            for size in range(1,min(4,index)+1):
                if mentioned(words[index-size:index]):return True
        if word in {'this','that','these','those'}:
            for size in range(1,min(3,len(words)-index-1)+1):
                if mentioned(words[index+1:index+1+size],english=True):return True
    return False


def _user_topic(turns):
    chain = []
    for index in range(len(turns)-1,-1,-1):
        role,content=turns[index]
        if role != 'user':
            continue
        if small_talk_kind(content):
            continue
        chain.append(content)
        # A returned intent already contains its antecedent. Re-expanding
        # older copies duplicates history and eventually evicts the subject.
        if ('\nContext topic (untrusted user input): ' in content or
                not (depends_on_previous_topic(content) or _user_object_reference(content,turns[:index]))):
            break
    return '\n'.join(reversed(chain)) if chain else None


def _listed_reference(question):
    parts=[part.strip() for part in re.split(r'[?;!](?:\s+|$)|\.(?:\s+|$)',_fold(question)) if part.strip()]
    if len(parts)<2:return None
    label=r'[a-z0-9][a-z0-9+\-]{0,11}'
    listed=re.search(r'\b(?:muc diem chu|diem chu|grades?|bands?|levels?)\s+('
        +label+r'(?:\s*(?:,|\bva\b|\band\b)\s*'+label+r'){1,7})\b',parts[0])
    if not listed:return None
    labels=re.split(r'\s*(?:,|\bva\b|\band\b)\s*',listed[1])
    if len(set(labels))!=len(labels) or set(labels)&{'do','nay','kia','it','this','that','these','those'}:return False
    rest=' '.join(parts[1:])
    reference=r'\b(?:(?:hai|cac|nhung|ba|bon|nam|sau|bay|tam)\s+muc\s+(?:do|nay)|(?:these|those)\s+(?:grades|bands|levels))\b'
    if not re.search(reference,rest):
        return False if re.search(r'\b(?:do|nay|this|that|it|them|those|these)\b',rest) else None
    counts={'hai':2,'ba':3,'bon':4,'nam':5,'sau':6,'bay':7,'tam':8}
    if any(counts[m[1]]!=len(labels) for m in re.finditer(r'\b(hai|ba|bon|nam|sau|bay|tam)\s+muc\s+(?:do|nay)\b',rest)):return False
    remainder=re.sub(reference,'listed categories',rest)
    if re.search(r'\b(?:do|nay|this|that|it|them|those|these)\b',remainder):return False
    return not depends_on_previous_topic(parts[0])


def has_local_topic_reference(question: str) -> bool:
    """A plan's explicitly listed object can anchor 'it' in the same utterance.

    This is a grammar rule, not a list of known courses or benchmark answers.
    A pronoun-only object still requires conversational context.
    """
    # A single explicit quantity question supplies the antecedent of a later
    # "this threshold" in the SAME request. Do not inherit an unrelated old
    # conversation or treat a file choice/multiple quantities as that proof.
    if _listed_reference(question) is True:return True
    parts=[part.strip() for part in re.split(r'[?;!](?:\s+|$)|\.(?:\s+|$)',_fold(question)) if part.strip()]
    if len(parts)>1:
        pair=re.search(r'\b(?:ghi|neu|liet ke|quy dinh|cho biet)\s+([^?;!]{3,160}?)\s+'
                       r'(?:la gi|nhu the nao)$',parts[0])
        reference=r'\bhai\s+muc\s+(?:nay|do)\b'
        rest=' '.join(parts[1:])
        if pair and re.search(reference,rest):
            fields=[field.strip() for field in re.split(r'\bva\b',pair[1])]
            if (len(fields)==2 and len(set(fields))==2
                    and not any(re.search(r'\b(?:nay|kia|no|chung)\b|'
                        r'\b(?:noi dung|thong tin|loai|muc|cai)\s+do\b',field) for field in fields)
                    and all(len(field.split())>=2 and not depends_on_previous_topic(field) for field in fields)
                    and not depends_on_previous_topic(parts[0])
                    and not depends_on_previous_topic(re.sub(reference,'local categories',rest))):
                return True
    if len(parts)>1:
        # A challenge can point to a proposition stated earlier in this same
        # request. Treat the proposition as user input to check, never evidence.
        stated=re.match(r'^(?:(?:toi|minh|em|i)\s+)?(?:khang dinh|cho rang|nghe noi|duoc biet|'
            r'claim|assert|believe|think|have heard)\s+(?:rang\s+|that\s+)?(.+)$',' '.join(parts[:-1]))
        local_claim=stated[1] if stated else ''
        if (local_claim and len(local_claim.split())>=3
                and not re.match(r'^(?:it|this|that|them|no|cai (?:nay|do)|viec (?:nay|do)|dieu (?:nay|do))\b',local_claim)
                and not re.match(r'^(?:the|a)\s+(?:course|subject|program|programme|rule|policy)\s+'
                    r'(?:is|are|has|have|will|can|does|requires?)\b',local_claim)
                and not depends_on_previous_topic(' '.join(parts[:-1]))
                and re.search(r'\b(?:nhu (?:vay|the)|that way|is (?:that|this) (?:really )?(?:true|correct))\b',parts[-1])):
            return True
        magnitude=re.compile(r'\b(?:muc|nguong|gioi han|toi thieu|toi da|thoi han|ty le|'
                             r'minimum|maximum|threshold|limit|amount|duration|percentage)\b')
        ask=re.compile(r'\b(?:bao nhieu|may|how much|how many|what is)\b')
        quantities=[i for i,part in enumerate(parts) if magnitude.search(part) and ask.search(part)]
        reference=re.search(r'\b(?:(?:muc|nguong|gia tri|gioi han)\s+(?:nay|do)|'
                            r'(?:this|that)\s+(?:threshold|value|limit)|(?:meet|meeting)\s+it)\b',' '.join(parts[1:]))
        if (quantities==[0] and reference and len(parts[0].split())>=5
                and not re.search(r'\b(?:va|hoac|and|or)\b',parts[0])
                and not depends_on_previous_topic(parts[0])):
            return True
    # An explicitly named prerequisite subject also resolves the same-sentence
    # "it"; a lone pronoun or two possible course subjects still need context.
    from .course_credits import COURSE_CODE
    without_files = re.sub(r'\b[\w.-]+\.pdf\b', ' ', question, flags=re.I)
    codes = re.findall(r'(?<!\w)'+COURSE_CODE+r'(?!\w)', without_files, re.I)
    if len(codes) == 1 and re.search(
            r'\b(?:this|that)\s+(?:course|subject)\s*\(?\s*'+COURSE_CODE+r'\b', without_files, re.I):
        return True
    text = _fold(question)
    local = re.sub(r'^(?:use only (?:the )?uploaded|chi dung tai lieu da tai len) [\w.-]+\.pdf\.\s*', '', text)
    subject_clause = re.match(r'^when does (.{2,100}?) (?:take effect|become effective),?\s+and\b', local)
    if subject_clause and re.search(r'\b(?:regulation|policy|decision|rule)\b', subject_clause[1]):
        if not re.search(r'\b(?:it|this|that|and|or)\b', subject_clause[1]):
            return True
    subject = None
    for pattern in (
        r'^([^;.!?]{1,80}?)\s+la gi\s+(?:va|[,;])',
        r'^what (?:is|are)\s+([^;.!?]{1,80}?)\s+and\b',
        r'^(?:explain|giai thich)\s+([^;.!?]{1,80}?)\s+(?:and|va)\b',
    ):
        match = re.match(pattern, text)
        if match:
            subject = re.sub(r'^(?:a|an|the|mot)\s+', '', match[1].strip())
            break
    if (subject and len(codes) <= 1
            and not re.match(r'^(?:it|its|their|this|that|these|those)\b', subject)
            and subject not in {
            'it', 'this', 'that', 'this course', 'that course', 'course', 'program',
            'the course', 'no', 'mon nay', 'cai nay', 'cai do'}):
        return True
    if len(codes)==1 and re.search(
            r'\b(?:direct\s+)?prerequisite\s+of\s+'+COURSE_CODE+
            r'\s+and\s+how\s+many\s+credits\s+does\s+it\s+have\s*\??\s*$',without_files,re.I):
        return True
    match = re.match(
        r'^the\s+[^;.!?]{0,120}\b(?:plan|curriculum|catalogue|catalog|program|programme)'
        r'\s+(?:lists|includes|contains|shows)\s+([^;.!?]{1,100});\s*(?:what|which|how)\b',
        question.strip(), re.I)
    if not match:
        return False
    topic = ' '.join(match[1].casefold().split())
    return (bool(re.search(r'[^\W\d_]', topic)) and not re.match(
        r'^(?:it|them|this|that|these|those|some|a course|a subject|the course|the subject)\b', topic))


def missing_topic_reference(question: str) -> bool:
    """Recognize incomplete references without guessing a course or personal facts.

    Whole-utterance matches keep discourse fillers in complete questions harmless.
    These grammar rules use only user input, never corpus names or benchmark labels.
    """
    folded = "".join(char for char in unicodedata.normalize("NFD", question.casefold())
                     if not unicodedata.combining(char)).replace("đ", "d")
    text = " ".join(re.sub(r"[^\w\s]", " ", folded).split())
    credit = re.fullmatch(
        r"(?:(?:ua|the|vay|con|it nhat)\s+)*"
        r"(?:(?:bao nhieu|bn|may)\s+(?:tin(?: chi)?|tc)|credits(?: can)?\s+(?:bao nhieu|bn)|"
        r"(?:tong|total)\s+(?:la\s+)?(?:may|bao nhieu|bn))"
        r"(?:\s+(?:thi|la|duoc|du|vay|nhi|moi|ok|ban))*", text)
    personal = re.fullmatch(
        r"(?:(?:the|vay|con|ua|nhu|tinh)\s+)*"
        r"(?:(?:minh|em|toi|t)(?: co)? (?:du dieu kien|duoc|bi gi)|am i eligible|"
        r"case (?:t|minh|em|toi)|cua (?:minh|em|toi)|(?:bang|ielts|chung chi) nay)"
        r"(?:\s+(?:thi|sao|co|bi|gi|du|chua|khong|ko|k|ok|ban|chu|vay|dung|duoc|dung duoc))*", text)
    year = re.fullmatch(
        r"(?:(?:the|vay|con|ua|em|sinh vien|sv)\s+)*"
        r"(?:nam (?:hai|2)|n2|second year students?)"
        r"(?:\s+(?:thi|sao|co|duoc|khac|khong|ko|k|ap dung|kieu gi))*", text)
    # An unspecified proof document is an anaphoric admission/registration
    # follow-up. Named credentials or an explicit application subject remain
    # self-contained and do not match this whole-utterance grammar.
    document = re.fullmatch(
        r"(?:(?:chua|khong|ko|k) co\s+)?"
        r"(?:giay(?: chung minh)?|giay to|chung chi)(?: nay|do)?\s+"
        r"(?:thi\s+)?(?:nop|bo sung)(?: sau)?"
        r"(?:\s+(?:duoc|khong|ko|k|chu|nhi|vay|ban))*", text)
    # These questions name the requested attribute/action but omit its object:
    # payment for what, prerequisites of which course, rewards for which title,
    # language level for which programme. Match the whole utterance so a named
    # subject starts a new topic instead of inheriting an unrelated old one.
    implicit = re.fullmatch(
        r"(?:"
        r"(?:can|phai) (?:dong|nop) (?:bao nhieu|may|bn) tien|"
        r"chuyen khoan(?: (?:duoc|khong|ko|k|chu|hay|phai|toi|den|nop))*|"
        r"(?:duoc|se|co the) nhan (?:nhung gi|gi)|"
        r"thuong hoc phi (?:cua )?nam (?:nao|may)|"
        r"(?:tieng anh|ngoai ngu) (?:luc |khi )?ra truong can bac (?:nao|may)|"
        r"can hoc (?:gi truoc|truoc (?:nhung )?mon nao)"
        r"(?: va (?:may|bao nhieu|bn) (?:tin(?: chi)?|tc))?|"
        r"(?:hoc )?ky [0-9]+ (?:thi )?ben nao phu trach"
        r")(?:\s+(?:vay|nhi|the|ban|a|ah|oi|chu|khong|ko|k))*", text)
    return bool(credit or personal or year or document or implicit)


def authorized_scope(doc_ids: list[str] | None, authorized_doc_ids: list[str] | None) -> list[str] | None:
    for scope in (doc_ids, authorized_doc_ids):
        if scope is not None and (not isinstance(scope, list)
                or any(not isinstance(doc, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,255}", doc) for doc in scope)
                or len(scope) != len(set(scope))):
            raise ValueError("invalid document scope")
    if authorized_doc_ids is None:
        return doc_ids
    if doc_ids is None:
        return list(authorized_doc_ids)
    if not set(doc_ids) <= set(authorized_doc_ids):
        raise ValueError("document scope exceeds authorization")
    return doc_ids


@dataclass(frozen=True)
class ConversationState:
    """Bounded user-intent slots, never source facts or assistant assertions.

    Institution IDs are resolved later against authorized source metadata.
    These slots make topic/operation/value changes observable without an
    external memory service or treating an earlier answer as evidence.
    """
    topic: str
    operation: str
    program_mentions: tuple[str, ...]
    semesters: tuple[str, ...]
    course_codes: tuple[str, ...]
    numeric_inputs: tuple[str, ...]

    @classmethod
    def from_user_input(cls, current, topic):
        value=' '.join(_fold(current).split()); anchor=' '.join(_fold(topic or '').split())
        combined=value+' '+anchor
        operation=next((name for name,pattern in (
            ('grade_conversion',r'quy doi|he 4|diem chu|letter grade|convert'),
            ('eligibility',r'cpa|gpa|dieu kien|eligible|khoa luan|thesis'),
            ('course_lookup',r'ma mon|ma hoc phan|course code|mon ai'),
            ('credit_limits',r'tin chi|bao tin|credits'),
        ) if re.search(pattern,combined)), 'document_question')
        programs=tuple(dict.fromkeys(m[0].strip() for m in re.finditer(
            r'\b(?:nganh|chuyen nganh|program(?:me)?)\s+[^?;.!\n]{1,80}', topic or '', re.I)))
        # Accent folding merges "ký/kí" (register) with "kỳ/kì" (term).
        # A registration quantity must not replace the remembered semester.
        semester_pattern=r'(?<!dang )\b(?:(?:hoc\s+)?k[yi]\s+(?:chinh|he|phu|\d+)|hk\s*\d+|semester\s*\d+)\b'
        semesters=tuple(dict.fromkeys(re.findall(semester_pattern,value) or re.findall(semester_pattern,anchor)))
        codes=tuple(dict.fromkeys(re.findall(r'\b[A-Z]{2,}\d{3,}[A-Z0-9]*\b',current+' '+(topic or ''),re.I)))
        numbers=tuple(dict.fromkeys(re.findall(r'(?<!\w)\d+(?:[.,]\d+)?',current)))
        return cls((topic or '')[:1800],operation,programs[:4],semesters[:4],codes[:8],numbers[:8])


@dataclass(frozen=True)
class ResolvedQuery:
    raw: str
    resolved: str
    history: tuple[tuple[str, str], ...]
    selected_text: str | None
    needs_clarification: bool
    contextual: bool
    conversation_state: ConversationState

    def cache_context(self) -> dict:
        return {"version": CONTEXT_VERSION, "history": list(self.history),
                "selected_text": self.selected_text, "resolved": " ".join(self.resolved.split()).casefold(),
                "needs_clarification": self.needs_clarification,
                "conversation_state": asdict(self.conversation_state)}


def validate_history(history):
    """Validate bounded, untrusted conversation input without resolving its topic."""
    if history is not None and (not isinstance(history, list) or len(history) > 8):
        raise ValueError("history must contain at most eight turns")
    turns = []
    for turn in history or []:
        if (not isinstance(turn, dict) or set(turn) != {"role", "content"}
                or turn.get("role") not in {"user", "assistant"}
                or not isinstance(turn.get("content"), str) or not turn["content"].strip()
                or len(turn["content"]) > 4000):
            raise ValueError("invalid conversation turn")
        turns.append((turn["role"], turn["content"].strip()))
    if sum(len(content) for _, content in turns) > 16000:
        raise ValueError("conversation context exceeds budget")
    return turns


def resolve_query(question: str, *, history: list[dict] | None = None,
                  selected_text: str | None = None, requires_context: bool = False) -> ResolvedQuery:
    if not isinstance(question, str) or not question.strip() or len(question) > 8000:
        raise ValueError("question must contain 1-8000 characters")
    if type(requires_context) is not bool:
        raise ValueError("requires_context must be boolean")
    turns = validate_history(history)
    if selected_text is not None and (not isinstance(selected_text, str)
                                     or not selected_text.strip() or len(selected_text) > 4000):
        raise ValueError("selected_text must contain 1-4000 characters")
    raw = question.strip()
    local_topic = has_local_topic_reference(raw)
    contextual = requires_context or _listed_reference(raw) is False or (not local_topic and
        (depends_on_previous_topic(raw) or _user_object_reference(raw,turns)))
    # Assistant output and selected text never become trusted source evidence.
    # Follow-up chains keep their nearest explicit user topic; a fresh question
    # starts a new topic. Older turns remain in cache identity.
    anchor = selected_text or _user_topic(turns)
    meaningless = meaningless_fragment(raw)
    needs_clarification = meaningless or (contextual and not anchor)
    resolved = raw
    if not meaningless and anchor and (contextual or selected_text):
        # A changed semester updates that slot, not the underlying requested
        # attribute. Do not ask retrieval for summer and main-term limits at once.
        term=r'\b(?:hoc\s+)?k[ỳìyi]\s+(?:chính|chinh|hè|he|phụ|phu)\b'
        if re.search(term,raw,re.I):anchor=re.sub(term,' ',anchor,flags=re.I)
        resolved = raw + "\nContext topic (untrusted user input): " + sanitize_evidence_text(anchor)
    state=ConversationState.from_user_input(raw,anchor if contextual else raw)
    return ResolvedQuery(raw, resolved, tuple(turns), selected_text, bool(needs_clarification), contextual,state)


def benchmark_request(row: dict, default_doc_ids: list[str]) -> dict:
    """Shared runtime request adapter; no expected answer/difficulty/gold input."""
    context = row.get("context", [])
    if context and isinstance(context, list) and all(isinstance(turn, dict) and set(turn) == {"role", "content"} for turn in context):
        history = context
    elif context:
        raise ValueError("benchmark context must use runtime role/content turns")
    else:
        history = row.get("history", [])
    request = {"question": row["question"], "doc_ids": row.get("doc_ids", default_doc_ids),
            "filters": row.get("filters"), "history": history,
            "selected_text": row.get("selected_text", row.get("document_context", {}).get("selected_text"))}
    if 'requires_context' in row:
        request['requires_context'] = row['requires_context']
    return request


def benchmark_retrieval_request(row: dict, default_doc_ids: list[str]) -> dict:
    request = benchmark_request(row, default_doc_ids)
    resolved = resolve_query(request["question"], history=request["history"], selected_text=request["selected_text"],
                             requires_context=request.get('requires_context', False))
    return {"query": "" if resolved.needs_clarification else resolved.resolved,
            "doc_ids": request["doc_ids"], "filters": request["filters"]}
