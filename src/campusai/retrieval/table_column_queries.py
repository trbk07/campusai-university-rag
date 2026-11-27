"""Anchor a requested source column and row labels without inventing cells."""
import json
import re
import unicodedata
from .table_links import _explicit_name_matches,_literal_phrase
from .tokenizer_vi import tokenize

def label(text):
    value=unicodedata.normalize('NFC',str(text))
    value=re.sub(r'(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])',' ',value)
    return ' '.join(value.split())

def named_column_sources(question,records):
    """Only the current query may identify literal headers and row labels.

    No merged cells are filled, no values inferred, and no source scope chosen.
    This is a candidate/ranking signal; grounding still verifies the answer.
    """
    query=label(str(question).partition('\nContext topic (untrusted user input): ')[0])
    tables={};headers=[];row_labels=[]
    for key,item in records.items():
        content=str(item.get('content',''));start=content.find('{"headers"')
        if start<0:continue
        try:
            grid=json.loads(content[start:]);hs=grid['headers'];rows=grid['rows']
            if (not isinstance(hs,list) or len(hs)<2 or not isinstance(rows,list) or not rows
                or any(not isinstance(h,str) for h in hs)
                or any(not isinstance(r,list) or len(r)!=len(hs) or any(not isinstance(c,str) for c in r) for r in rows)):
                continue
        except (ValueError,TypeError,KeyError):continue
        names=[label(h) for column,h in enumerate(hs[1:],1) if 2<=len(tokenize(label(h)))<=8
            and len(h)<=100 and sum(c.isalpha() for c in h)>=4
            and any(r[column].strip() for r in rows)]
        labels=[label(r[0]) for r in rows if 2<=len(tokenize(label(r[0])))<=8
            and len(r[0])<=80 and any(c.isalpha() for c in r[0])]
        if names and labels:
            tables[key]=(names,labels);headers.extend(names);row_labels.extend(labels)
    matched_headers=_explicit_name_matches(query,headers)
    matched_rows=_explicit_name_matches(query,row_labels)
    return [key for key,(names,labels) in tables.items()
        if any(_literal_phrase(h) in matched_headers for h in names)
        and any(_literal_phrase(r) in matched_rows for r in labels)]
