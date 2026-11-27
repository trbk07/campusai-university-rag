import hashlib
import pymupdf
import pytest
from scripts.evaluation.download_sources import download


def original_pdf():
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40,40),'Original source fixture')
        return pdf.tobytes()


def source(digest=None):
    return dict(id='fixture',filename='original.pdf',url='https://university.example/original.pdf',sha256=digest)


def test_pinned_existing_pdf_is_verified_without_a_network_request(tmp_path,monkeypatch):
    raw=original_pdf();(tmp_path/'original.pdf').write_bytes(raw)
    monkeypatch.setattr('scripts.evaluation.download_sources.urlopen',lambda *a,**k:pytest.fail('Unexpected network request'))
    result=download(dict(sources=[source(hashlib.sha256(raw).hexdigest())]),tmp_path)
    assert result['all_downloaded'] and result['provider_requests']==0
    assert result['sources'][0]['hash_pinned'] and result['sources'][0]['pages']==1


def test_changed_pdf_never_replaces_a_pinned_source(tmp_path):
    raw=original_pdf();(tmp_path/'original.pdf').write_bytes(raw)
    result=download(dict(sources=[source('a'*64)]),tmp_path)
    assert not result['all_downloaded']
    assert result['sources'][0]['detail']=='source_hash_mismatch'
    assert (tmp_path/'original.pdf').read_bytes()==raw


def test_unpinned_manifest_requires_an_explicit_preparation_flag(tmp_path):
    with pytest.raises(ValueError,match='source_hash_required'):
        download(dict(sources=[source()]),tmp_path)


def test_manifest_filename_cannot_escape_the_source_directory(tmp_path):
    row={**source('a'*64),'filename':'../original.pdf'}
    with pytest.raises(ValueError,match='invalid_source_filename'):
        download(dict(sources=[row]),tmp_path)
