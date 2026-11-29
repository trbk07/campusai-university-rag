"""Serving must preserve the provider identity used for native measurement."""
from types import SimpleNamespace
import pytest

from scripts.operations import serve_uet
from scripts.operations import encoder_assets
from campusai.retrieval import dense_index, model_runtime


def test_serving_pins_primary_without_mutating_workstation_environment(monkeypatch, tmp_path):
    monkeypatch.setenv('CAMPUSAI_MULTI_PROVIDER', 'true')
    monkeypatch.setenv('GROQ_API_KEY', 'dummy-unused-fixture')
    def configure(root, env):
        env.update(CAMPUSAI_DENSE_MODEL='fixture', CAMPUSAI_DENSE_REVISION='pinned',
                   CAMPUSAI_DENSE_MANIFEST_SHA256='fixture-hash')
    monkeypatch.setattr(encoder_assets, 'configure_encoder', configure)
    monkeypatch.setattr(encoder_assets, 'verify_encoder', lambda env: tmp_path)
    monkeypatch.setattr(serve_uet.BM25Index, 'load', lambda path: object())
    monkeypatch.setattr(dense_index.DenseIndex, 'load', lambda *a, **k: object())
    monkeypatch.setattr(model_runtime, 'retrieval_runtime', lambda: SimpleNamespace(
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


@pytest.mark.parametrize('vector,valid', [([.1, .2], True), ([.1], False),
                                       ([.1, float('nan')], False)])
def test_public_preload_finishes_before_provider_or_readiness(monkeypatch, tmp_path, vector, valid):
    events = []
    def configure(root, env):
        env.update(CAMPUSAI_DENSE_MODEL='fixture', CAMPUSAI_DENSE_REVISION='pinned',
                   CAMPUSAI_DENSE_MANIFEST_SHA256='fixture-hash')
    monkeypatch.setattr(encoder_assets, 'configure_encoder', configure)
    monkeypatch.setattr(encoder_assets, 'verify_encoder', lambda env: tmp_path)
    monkeypatch.setattr(serve_uet.BM25Index, 'load', lambda path: object())
    def encode(text):
        events.append('encode')
        assert text == 'CampusAI startup readiness check'
        return vector
    monkeypatch.setattr(dense_index.DenseIndex, 'load', lambda *a, **k:
        SimpleNamespace(manifest={'embedding_dimension': 2}, encode_query=encode))
    monkeypatch.setattr(model_runtime, 'retrieval_runtime', lambda: SimpleNamespace(
        register_encoder_snapshot=lambda *a: events.append('verified_snapshot')))
    def llm(*a, **k):
        events.append('provider_constructed')
        return SimpleNamespace(close=lambda: None)
    monkeypatch.setattr(serve_uet, 'create_llm', llm)
    monkeypatch.setattr(serve_uet, 'make_uet_wsgi_app', lambda *a: events.append('ready_app'))
    if valid:
        serve_uet.build_application(tmp_path, preload_encoder=True)
        assert events == ['verified_snapshot', 'encode', 'provider_constructed', 'ready_app']
    else:
        with pytest.raises(ValueError, match='preloaded_encoder_dimension'):
            serve_uet.build_application(tmp_path, preload_encoder=True)
        assert events == ['verified_snapshot', 'encode']
