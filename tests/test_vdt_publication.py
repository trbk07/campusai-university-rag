import csv
import gzip
import json

import pytest

from scripts.evaluation.publish_saved_results import publish,redact


def test_publication_redacts_text_identifiers_without_damaging_telemetry_or_hashes():
    value=dict(content='Fictional identifier 123456789012; public year2034.',digest='a123456789012b',
        monotonic_ns=123456789012,nested=['123456789'])
    receipt=[];result=redact(value,receipt)
    assert result['content']=='Fictional identifier [REDACTED_LONG_NUMERIC_IDENTIFIER]; public year2034.'
    assert result['digest']==value['digest'] and result['monotonic_ns']==value['monotonic_ns']
    assert result['nested']==['[REDACTED_LONG_NUMERIC_IDENTIFIER]']
    assert len(receipt)==2 and '123456789012' not in json.dumps(receipt)


def test_saved_trace_and_nested_csv_are_published_without_mutating_originals(tmp_path):
    trace=tmp_path/'raw.jsonl';value=dict(id='case',content='Example identifier 123456789012',elapsed_seconds=2.5)
    trace.write_text(json.dumps(value)+'\n',encoding='utf-8');original=trace.read_bytes()
    source=tmp_path/'raw.csv'
    with source.open('w',encoding='utf-8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=['ID','Chunks']);writer.writeheader()
        writer.writerow(dict(ID='case',Chunks=json.dumps([dict(content='123456789',timestamp=1234567890)])))
    out=tmp_path/'public';result=publish(trace,source,out)
    assert trace.read_bytes()==original and result['turns']==1 and result['model_calls']==0
    with gzip.open(out/'trace.jsonl.gz','rt',encoding='utf-8') as stream:
        published=json.loads(stream.read())
    assert published['elapsed_seconds']==2.5 and '123456789012' not in published['content']
    with (out/'results.csv').open(encoding='utf-8',newline='') as stream:
        chunks=json.loads(next(csv.DictReader(stream))['Chunks'])
    assert chunks[0]['content']=='[REDACTED_LONG_NUMERIC_IDENTIFIER]' and chunks[0]['timestamp']==1234567890
    with pytest.raises(FileExistsError,match='publication_directory_already_exists'):publish(trace,source,out)


def test_credential_shaped_text_is_not_silently_published():
    with pytest.raises(ValueError,match='credential_shaped_text'):
        redact('api_key='+('x'*30),[])


def test_identity_table_with_spaced_identifiers_is_removed_with_its_metadata():
    value=dict(chunk_id='original-chunk',doc_id='f'*64,content='CCCD table: fictional spaced identifier',
        metadata=dict(rows=[['123 456 789']],headers=['CCCD']))
    result=redact(value,[])
    assert result['chunk_id']==value['chunk_id'] and result['doc_id']==value['doc_id']
    assert '123 456 789' not in json.dumps(result)
    assert result['metadata']['redacted_identity_table_metadata']
