import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re

from scripts.dev.secret_scan import PATTERNS


IDENTIFIER=re.compile(r'(?<![A-Za-z0-9])\d{9,13}(?![A-Za-z0-9])')
IDENTITY_FIELDS=re.compile(r'\b(?:cccd|cmnd|passport|ssn)\b',re.I)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def redact(value,receipt,path='$'):
    if isinstance(value,str):
        if any(pattern.search(value) for pattern in PATTERNS):raise ValueError('credential_shaped_text_in_publication_input')
        if IDENTITY_FIELDS.search(value):
            original=hashlib.sha256(value.encode()).hexdigest()
            receipt.append(dict(path=path,reason='identity_document_fields',original_string_sha256=original))
            return '[SOURCE_TEXT_WITH_IDENTITY_DOCUMENT_FIELDS_REDACTED; sha256='+original+']'
        result,count=IDENTIFIER.subn('[REDACTED_LONG_NUMERIC_IDENTIFIER]',value)
        if count:receipt.append(dict(path=path,matches=count,original_string_sha256=hashlib.sha256(value.encode()).hexdigest()))
        return result
    if isinstance(value,list):return [redact(item,receipt,path+'/'+str(i)) for i,item in enumerate(value)]
    if isinstance(value,dict):
        if isinstance(value.get('content'),str) and IDENTITY_FIELDS.search(value['content']) and 'metadata' in value:
            original=value['metadata'];value={**value,'metadata':dict(redacted_identity_table_metadata=True,
                original_sha256=hashlib.sha256(json.dumps(original,sort_keys=True,ensure_ascii=False).encode()).hexdigest())}
        return {key:redact(item,receipt,path+'/'+str(key)) for key,item in value.items()}
    return value


def publish(trace,csv_input,output):
    trace,csv_input,output=Path(trace),Path(csv_input),Path(output)
    if output.exists():raise FileExistsError('publication_directory_already_exists')
    output.mkdir(parents=True);redactions=[];count=0
    with (output/'trace.jsonl.gz').open('xb') as raw,gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0) as compressed:
        for line in trace.read_text(encoding='utf-8').splitlines():
            if not line.strip():continue
            value=redact(json.loads(line),redactions,'trace/'+str(count));count+=1
            compressed.write((json.dumps(value,ensure_ascii=False)+'\n').encode())
    with csv_input.open(encoding='utf-8-sig',newline='') as source,(output/'results.csv').open('x',encoding='utf-8',newline='') as target:
        reader=csv.DictReader(source);writer=csv.DictWriter(target,fieldnames=reader.fieldnames);writer.writeheader()
        for i,row in enumerate(reader):
            result={}
            for key,value in row.items():
                if key=='Trace File' and value==trace.name:value='trace.jsonl.gz'
                if key=='Trace File' and value==trace.name:value='trace.jsonl.gz'
                parsed=None
                if value.startswith(('[','{')):
                    try:parsed=json.loads(value)
                    except json.JSONDecodeError:pass
                result[key]=(json.dumps(redact(parsed,redactions,'csv/'+str(i)+'/'+key),ensure_ascii=False)
                    if isinstance(parsed,(list,dict)) else redact(value,redactions,'csv/'+str(i)+'/'+key))
            writer.writerow(result)
    manifest=dict(kind='SAVED_RESULTS_PUBLICATION_WITH_IDENTIFIER_REDACTIONS',turns=count,
        original_trace_sha256=digest(trace),original_csv_sha256=digest(csv_input),
        public_trace_sha256=digest(output/'trace.jsonl.gz'),public_csv_sha256=digest(output/'results.csv'),
        original_files_changed=False,model_calls=0,redactions=redactions,
        policy='Conservatively redact9-13 digit numeric identifiers and text/table metadata containing identity-document fields; retain numeric telemetry and provenance hashes. Original source-bound traces remain local.',
        grading='Publication is not an automatic quality judgment. Preserve unresolved labels.')
    (output/'publication.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    return manifest


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--trace',type=Path,required=True)
    parser.add_argument('--csv',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();result=publish(args.trace,args.csv,args.output)
    print(json.dumps(dict(turns=result['turns'],redacted_strings=len(result['redactions']),model_calls=0)))


if __name__=='__main__':main()
