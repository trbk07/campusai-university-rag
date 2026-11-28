import json
from io import BytesIO
from wsgiref.util import setup_testing_defaults

from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.uet_web import make_uet_wsgi_app


def test_uet_http_serves_citations_and_exposes_no_upload_route():
    class Selector:
        def generate_json(self, prompt, *, schema):
            return {"evidence_ids": [1]}

    items = [{
        "chunk_id": "tuition-1", "page": 10, "heading_path": ["Tuition"], "content": "CN1 | 44.000.000 đồng",
        "metadata": {
            "admission_year": 2026, "status": "official", "topic": "tuition",
            "canonical_url": "https://uet.vnu.edu.vn/source.pdf",
        },
    }]
    dense = DenseIndex()
    dense.build(items, corpus_id="test-uet")
    app = make_uet_wsgi_app(BM25Index(items), dense, Selector())

    def request(method, path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else b""
        environ = {}
        setup_testing_defaults(environ)
        environ.update({
            "REQUEST_METHOD": method, "PATH_INFO": path, "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": str(len(body)), "wsgi.input": BytesIO(body),
        })
        statuses = []
        response = app(environ, lambda status, headers: statuses.append(int(status.split()[0])))
        return statuses[0], json.loads(b"".join(response))

    assert request("GET", "/ready")[1]["snapshot"] == "test-uet"
    status, body = request("POST", "/api/query", {"question": "Học phí CN1 2026"})
    assert status == 200 and body["status"] == "answered" and body["citations"][0]["page"] == 10
    assert request("POST", "/api/query", {"question": "Học phí", "admission_year": True})[0] == 400
    assert request("POST", "/api/documents/upload")[0] == 404
    assert request("GET", "/metrics")[0] == 404
