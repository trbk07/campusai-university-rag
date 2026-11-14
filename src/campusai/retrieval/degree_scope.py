"""Respect explicit degree scope when retrieving registration policy chapters."""
import re
from .tokenizer_vi import source_body


_DEGREES = {
    'master': r'\b(?:cao hoc|thac s[yi]|ths|masters?|msc|mba)\b',
    'doctor': r'\b(?:tien si|doctoral|doctorate|phd)\b',
    'bachelor': r'\b(?:cu nhan|undergraduate|bachelors?)\b',
}


def registration_degree_records(question, records):
    from .institution_scope import folded
    query = folded(question)
    if not (re.search(r'\b(?:dang k[yi]|registration|register|enrol|credits?|tin chi|tc)\b', query)
            and re.search(r'\b(?:k[yi]|semester|term|toi da|toi thieu|limits?|maximum|minimum)\b', query)):
        return records
    requested = {degree for degree, pattern in _DEGREES.items() if re.search(pattern, query)}
    if len(requested) != 1 or re.search(r'\b(?:so sanh|compare|giong|khac|same|different)\b', query):
        return records
    target = next(iter(requested))
    selected = {}
    for key, item in records.items():
        body = folded(source_body(item))
        # Only a printed registration heading scopes the entire passage.
        # Mentions of an entry qualification or another degree in prose do not.
        heading = re.search(r'\bdang k[yi] hoc tap chuong trinh '
                            r'(dai hoc|cu nhan|thac si|tien si)\b', body[:240])
        owner = {'dai hoc':'bachelor', 'cu nhan':'bachelor', 'thac si':'master', 'tien si':'doctor'}.get(heading[1]) if heading else None
        if owner is None:
            heading = re.search(r'\b(?:registration|course enrolment) (?:rules for |policy for )?'
                r'(?:the )?(bachelor|master|doctoral)(?:s| s)? (?:programme|program|degree)\b', body[:240])
            if heading:
                owner = {'bachelor':'bachelor', 'master':'master', 'doctoral':'doctor'}[heading[1]]
        if owner is None or owner == target:
            selected[key] = item
    return selected



def preserve_degree_prefix(raw, start, end, source_names=()):
    """A fuzzy school-name pair must not consume 'hoc' from 'cao hoc'."""
    from .institution_scope import folded
    words=list(re.finditer(r'[^\W_]+', raw))
    names={folded(name) for name in source_names}
    for index, word in enumerate(words):
        if (word.start() == start and index and folded(word[0]) == 'hoc'
                and folded(words[index - 1][0]) == 'cao'
                and index + 1 < len(words) and words[index + 1].start() < end
                and folded(raw[start:end]) not in names):
            return words[index + 1].start(), end
    return start, end
