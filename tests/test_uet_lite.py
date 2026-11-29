"""Lexical profile must reuse serving scoping without importing encoder stacks."""
import os
from pathlib import Path
import subprocess
import sys

from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.uet import retrieve_uet


def test_lexical_serving_keeps_programme_year_and_status_filters():
    items = [dict(chunk_id=str(i), content=text, metadata=dict(admission_year=year, topic='programmes', status=status))
             for i,text,year,status in [(1,'CN1 Chỉ tiêu 100',2026,'official'),
                                        (2,'CN8 Chỉ tiêu 100',2026,'official'),
                                        (3,'CN1 Chỉ tiêu 100',2025,'official'),
                                        (4,'CN1 Chỉ tiêu 100',2026,'provisional')]]
    result = retrieve_uet('CN1 Chỉ tiêu', BM25Index(items), None, year=2026, topic='programmes')
    assert [x['chunk_id'] for x in result] == ['1']


def test_lexical_entrypoint_does_not_import_ingestion_or_dense_dependencies():
    code = '''
import importlib.abc,sys
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'torch','transformers','sentence_transformers','nvidia','fitz','pymupdf','pandas','pdfplumber'}:
            raise RuntimeError('forbidden Lite import: '+fullname)
sys.meta_path.insert(0,Block())
from scripts.operations import serve_uet
from scripts.operations.serve_uet_public import server_options
assert server_options('127.0.0.1',8000)['threads']==4
'''
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable,'-c',code],cwd=root,capture_output=True,text=True,
                            env={**os.environ,'PYTHONPATH':str(root/'src')+os.pathsep+str(root)})
    assert result.returncode == 0, result.stderr
