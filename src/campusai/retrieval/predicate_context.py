import re
from collections import OrderedDict
import hashlib
import json
from threading import RLock
import time

from .institution_scope import _CONTEXT, _school_clarification, resolve_institution_request, folded, _unidentified_source_switch


def prior_user_institution(question, documents, history, candidates):
    raw, separator, topic = question.partition(_CONTEXT)
    if not history or _unidentified_source_switch(raw, documents):
        return ''
    scope = resolve_institution_request(topic, documents) if separator else None
    if scope is not None and (scope.needs_clarification or not scope.doc_ids):
        return ''
    if scope is None and not re.match(r'^(?:vay|the|sau do|con|cung|what about|then|and|so)\b', folded(raw)):
        return ''
    for role, text in reversed(history):
        if role == 'assistant' and _school_clarification(text):
            return ''
        if role != 'user':
            continue
        previous = resolve_institution_request(text, documents)
        if previous.needs_clarification:
            return ''
        if previous.doc_ids:
            if scope is not None and previous.doc_ids != scope.doc_ids:
                return ''
            owner = next((c for c in candidates if set(c['doc_ids']) == set(previous.doc_ids)), None)
            return owner['name'] if owner is not None and len(owner['name']) <= 120 else ''
    return ''


class VerifiedUserSourceMemory:
    def __init__(self):
        self.entries = OrderedDict()
        self.lock = RLock()

    def _key(self, question, candidates, history):
        context = []
        for turn in history:
            role, text = (turn['role'], turn['content']) if isinstance(turn, dict) else turn
            if role == 'user':
                context.append((role, text))
            elif role == 'assistant' and _school_clarification(text):
                context.append(('clarification', True))
        payload = [candidates, question, context]
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()

    def remember(self, question, documents, history, doc_ids):
        from .institution_scope import institution_alias_candidates
        candidates = institution_alias_candidates(documents)
        owner = next((c for c in candidates if set(c['doc_ids']) == set(doc_ids)), None)
        if owner is None:
            return
        key = self._key(question, candidates, history)
        with self.lock:
            self.entries[key] = (time.monotonic() + 300, owner['name'])
            self.entries.move_to_end(key)
            while len(self.entries) > 128:
                self.entries.popitem(last=False)

    def identity_view(self, question, documents, history):
        with self.lock:
            if not self.entries:
                return question, history
        raw, separator, topic = question.partition(_CONTEXT)
        from .institution_scope import _reference_only, institution_alias_candidates
        if _reference_only(raw, documents):
            return question, history
        candidates = institution_alias_candidates(documents)
        rewritten = []
        prefix = []
        chosen_topic = topic
        changed = False
        turns = [(t['role'], t['content']) if isinstance(t, dict) else t for t in history]
        boundary = max((i for i, (role, text) in enumerate(turns)
            if role == 'assistant' and _school_clarification(text)), default=-1)
        with self.lock:
            for index, (role, text) in enumerate(turns):
                item = self.entries.get(self._key(text, candidates, prefix)) if role == 'user' and index > boundary else None
                if item and item[0] > time.monotonic():
                    rewritten.append((role, item[1]))
                    changed = True
                    if topic == text:
                        chosen_topic = item[1]
                else:
                    rewritten.append((role, text))
                prefix.append((role, text))
        return raw + separator + chosen_topic if separator else raw, rewritten if changed else history
