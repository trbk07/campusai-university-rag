"""Bounded recovery of visibly clipped paragraph-line suffixes from pixels.

No lexical correction or inferred punctuation: the existing prefix is immutable.
Two local reads of the same physical line must independently agree on the tail.
"""
import math
import re
import unicodedata
from difflib import SequenceMatcher

LINE_TAIL_POLICY = 'pixel-paragraph-tail-v1'


def _canonical(value):
    return unicodedata.normalize('NFC', value).casefold().split()


def verified_tail(original, first, second):
    """Authorize only a short, identically read suffix after an exact anchor."""
    if not isinstance(original, str) or original.rstrip().endswith(('.', '!', '?', ';', ':')):
        return None
    old = _canonical(original)
    if not 10 <= len(old) <= 100:
        return None
    tails = []
    for read in (first, second):
        if not isinstance(read, (tuple, list)) or len(read) != 2:
            return None
        observed, confidence = read
        if (not isinstance(observed, str) or '\n' in observed.strip() or len(observed) > 4096
                or type(confidence) not in (int, float) or not math.isfinite(confidence)
                or not .9 <= confidence <= 1):
            return None
        tokens = observed.strip().split()
        prefix = ' '.join(tokens[:len(old)])
        canonical = _canonical(prefix)
        if (len(tokens) <= len(old) or len(tokens) > len(old)+6
                or canonical[-3:] != old[-3:]
                or SequenceMatcher(None, old, canonical, autojunk=False).ratio() < .85
                or re.findall(r'\d+(?:[.,]\d+)?', original) != re.findall(r'\d+(?:[.,]\d+)?', prefix)):
            return None
        tail = ' '.join(tokens[len(old):])
        if len(tail) > 120 or not any(c.isalpha() for c in tail):
            return None
        tails.append(tail)
    return tails[0] if _canonical(tails[0]) == _canonical(tails[1]) else None


def _box(value, width, height):
    return (isinstance(value, (tuple, list)) and len(value) == 4
            and all(type(n) in (int, float) and math.isfinite(n) for n in value)
            and 0 <= value[0] < value[2] <= width and 0 <= value[1] < value[3] <= height)


def _candidate(gray, lines, index):
    """Find adjacent paragraph geometry plus contiguous omitted tail ink."""
    import numpy as np
    if not 0 < index < len(lines)-1:
        return None
    neighbors = lines[index-1:index+2]
    height, width = gray.shape
    if any(not _box(row.get('bbox'), width, height) or not isinstance(row.get('text'), str)
           or len(row['text'].split()) < 8 for row in neighbors):
        return None
    previous, current, following = [row['bbox'] for row in neighbors]
    a, b, c, d = current
    h = d-b
    right = min(previous[2], following[2])
    if (not 8 <= h <= 100 or min(len(lines[index]['text'].split()), 100) < 10
            or abs(previous[2]-following[2]) > h
            or any(abs(box[0]-a) > 3*h or not .6*h <= box[3]-box[1] <= 1.6*h
                   for box in (previous, following))
            or not -.3*h <= b-previous[3] <= 2*h
            or not -.3*h <= following[1]-d <= 2*h
            or not 1.5*h <= right-c <= .4*(right-a)):
        return None
    pad = max(2, min(5, round(h*.22)))
    box = [max(0, int(a)-2), max(0, int(b)-pad), min(width, math.ceil(right)+3), min(height, math.ceil(d)+pad)]
    ink = gray[box[1]:box[3], box[0]:box[2]] < 160
    if not ink.size or ink.mean() > .35:
        return None
    # Physical table rules and a persistent column gap are not paragraph tails.
    if (ink.sum(axis=0).max() > .85*ink.shape[0]
            or ink.sum(axis=1).max() > .8*ink.shape[1]):
        return None
    tail = ink[:, max(0, math.ceil(c)-box[0]):]
    occupied = np.flatnonzero(tail.sum(axis=0) >= 2)
    if (len(occupied) < 8 or occupied[0] > 1.5*h
            or tail.shape[1]-occupied[-1] > 1.5*h
            or max(np.diff(occupied), default=0) > 1.5*h):
        return None
    return box


def recover_line_tails(gray, text, lines, read_line, *, max_lines=8):
    """Read at most eight suspects twice; preserve every other source character."""
    import numpy as np
    copied = [dict(row) for row in lines]
    audit = {'policy': LINE_TAIL_POLICY, 'corrections': [], 'checked_lines': 0, 'unresolved_count': 0}
    if (not isinstance(gray, np.ndarray) or gray.ndim != 2 or gray.size > 20_000_000
            or len(lines) > 4096 or type(max_lines) is not int or not 0 <= max_lines <= 8):
        return text, copied, audit
    for index, line in enumerate(lines):
        if audit['checked_lines'] >= max_lines:
            break
        original = line.get('text', '')
        if not original or text.count(original) != 1:
            continue
        box = _candidate(gray, lines, index)
        if box is None:
            continue
        audit['checked_lines'] += 1
        first, second = read_line(box, 1), read_line(box, 2)
        tail = verified_tail(original, first, second)
        if tail is None:
            audit['unresolved_count'] += 1
            continue
        replacement = original.rstrip() + ' ' + tail
        text = text.replace(original, replacement, 1)
        copied[index] = {**line, 'text': replacement, 'bbox': [line['bbox'][0], line['bbox'][1], box[2], line['bbox'][3]]}
        audit['corrections'].append({'original': original, 'replacement': replacement,
                                    'bbox': box, 'confidence': min(first[1], second[1]),
                                    'observations': [{'scale': scale, 'text': observed, 'confidence': confidence}
                                        for scale, (observed, confidence) in enumerate((first, second), 1)]})
    return text, copied, audit


def validate_line_review(audit, bounds, text):
    """Validate worker proof coordinates, count, immutable prefix and binding."""
    if (not isinstance(audit, dict) or audit.get('policy') != LINE_TAIL_POLICY
            or type(audit.get('checked_lines')) is not int or not 0 <= audit['checked_lines'] <= 8
            or type(audit.get('unresolved_count')) is not int
            or not 0 <= audit['unresolved_count'] <= audit['checked_lines']
            or not isinstance(audit.get('corrections'), list)
            or len(audit['corrections'])+audit['unresolved_count'] != audit['checked_lines']):
        raise ValueError('invalid OCR line-tail audit')
    for row in audit['corrections']:
        if not isinstance(row, dict):
            raise ValueError('invalid OCR line-tail correction')
        original, replacement, confidence = row.get('original'), row.get('replacement'), row.get('confidence')
        box = row.get('bbox')
        observations = row.get('observations')
        if (not isinstance(observations, list) or len(observations) != 2
                or any(not isinstance(value, dict) or value.get('scale') != scale
                       for scale, value in enumerate(observations, 1))):
            raise ValueError('missing OCR line-tail observations')
        reads = [(value.get('text'), value.get('confidence')) for value in observations]
        if (not isinstance(original, str) or not isinstance(replacement, str)
                or not replacement.startswith(original.rstrip()+' ')
                or verified_tail(original, *reads) != replacement[len(original.rstrip())+1:]
                or confidence != min(reads[0][1], reads[1][1])
                or text.count(replacement) != 1 or not _box(box, 100000, 100000)
                or bounds is not None and not (bounds[0] <= box[0] < box[2] <= bounds[2]
                    and bounds[1] <= box[1] < box[3] <= bounds[3])):
            raise ValueError('invalid or unbound OCR line-tail correction')
    return audit
