"""Serving must preserve the provider identity used for native measurement."""
from types import SimpleNamespace

from scripts.operations import serve_uet


def test_serving_pins_primary_without_mutating_workstation_environment(monkeypatch, tmp_path):
    monkeypatch.setenv('CAMPUSAI_MULTI_PROVIDER', 'true')
    monkeypatch.setenv('GROQ_API_KEY', 'dummy-unused-fixture')
    def configure(root, env):
        env.update(CAMPUSAI_DENSE_MODEL='fixture', CAMPUSAI_DENSE_REVISION='pinned',
                   CAMPUSAI_DENSE_MANIFEST_SHA256='fixture-hash')
    monkeypatch.setattr(serve_uet, 'configure_encoder', configure)
    monkeypatch.setattr(serve_uet, 'verify_encoder', lambda env: tmp_path)
    monkeypatch.setattr(serve_uet.BM25Index, 'load', lambda path: object())
    monkeypatch.setattr(serve_uet.DenseIndex, 'load', lambda *a, **k: object())
    monkeypatch.setattr(serve_uet, 'retrieval_runtime', lambda: SimpleNamespace(
        register_encoder_snapshot=lambda *a: None))
    calls = []
    client = SimpleNamespace(close=lambda: None)
    def factory(path, *, environ, state_root):
        calls.append((environ['CAMPUSAI_MULTI_PROVIDER'], state_root))
        return client
    monkeypatch.setattr(serve_uet, 'create_llm', factory)
    monkeypatch.setattr(serve_uet, 'make_uet_wsgi_app', lambda *a: 'app')
    assert serve_uet.build_application(tmp_path, state_root=tmp_path)[0] == 'app'
    assert calls == [('false', tmp_path)]
    assert serve_uet.os.environ['CAMPUSAI_MULTI_PROVIDER'] == 'true'
