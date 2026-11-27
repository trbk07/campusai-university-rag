"""Keep literal captioned numeric row runs together; never reconstruct cells."""
import re

_CAPTION=re.compile(r'^(?:bảng|bang|table)\s+\d+(?:\s*[:.]|\s+\S)',re.I)
_INDEX=re.compile(r'^(\d{1,4})\s+(\S.*)$')
_NUMBER=re.compile(r'(?<!\w)\d+(?:[.,]\d+)?(?!\w)')
_BOUNDARY=re.compile(r'^(?:#{1,6}\s+|\d+(?:\.\d+)*[.)]\s+|'
    r'(?:điều|dieu|article|chương|chuong|chapter|mục|section)\s+)',re.I)


def indexed_numeric_row(line):
    """Recognize literal pipe-separated indexed data without reading values.

    A numeric operand/code in the body distinguishes a grid from a numbered
    title containing a decorative separator. No cell is inferred or changed.
    """
    match=re.fullmatch(r'\|?\s*\d{1,4}[.)]?\s*\|\s*(\S.*)',line.strip())
    return bool(match and re.search(r'\d',match[1]))


def numeric_table_lines(lines):
    """Protect caption-proven runs and explicit indexed numeric grid rows."""
    return captioned_numeric_lines(lines) | {i for i,line in enumerate(lines) if indexed_numeric_row(line)}


def captioned_numeric_lines(lines):
    """Return body-line indexes inside a bounded, caption-proven row block.

    At least three numeric rows with consecutive literal indexes are required.
    Their values, broken labels, wrap lines and missing cells stay unchanged.
    Explicit section boundaries and a new bare-number title stop the block.
    """
    protected=set()
    for start,caption in enumerate(lines):
        if len(caption)>180 or not _CAPTION.match(caption):continue
        candidates=[];end=start+1
        for index in range(start+1,min(len(lines),start+129)):
            line=lines[index]
            if _CAPTION.match(line) or _BOUNDARY.match(line):break
            indexed=_INDEX.match(line)
            if indexed:
                body=indexed[2]
                numeric=(len(line)<=160 and len(line.split())<=16
                         and len(_NUMBER.findall(body))>=2 and not body.endswith(('.', ';', '?', '!')))
                placeholder=bool(re.search(r'(?:\||\b[A-Z]{1,8})\s+[-–—]\s*$',body))
                if not numeric and not placeholder:break
                candidates.append((index,int(indexed[1]),numeric))
            end=index+1
        # There must be a literal header between caption and first indexed row.
        if not candidates or candidates[0][0]-start>8:continue
        if not any(len(lines[i].split())>=2 and any(c.isalpha() for c in lines[i])
                   for i in range(start+1,candidates[0][0])):continue
        run=[];proved=False
        for candidate in candidates:
            if run and (candidate[1]!=run[-1][1]+1 or candidate[0]-run[-1][0]>4):run=[]
            run.append(candidate)
            if sum(row[2] for row in run)>=3:proved=True
        if proved:protected.update(range(start+1,end))
    return protected
