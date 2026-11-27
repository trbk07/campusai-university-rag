"""Historical evaluation code must never mix with current app modules."""
from types import SimpleNamespace
import pytest
from scripts.release.trace_snapshot_run import assert_module_origins, verified_hashes


def test_snapshot_accepts_only_its_own_module_paths(tmp_path):
    source = tmp_path / 'snapshot'
    origins = assert_module_origins(source, {'campusai.rag': SimpleNamespace(
        __file__=str(source / 'src/campusai/rag/__init__.py'))})
    assert len(origins) == 1


def test_snapshot_rejects_a_current_worktree_module(tmp_path):
    with pytest.raises(ValueError, match='mixed_candidate_module_origin'):
        assert_module_origins(tmp_path / 'snapshot', {'campusai.rag': SimpleNamespace(
            __file__=str(tmp_path / 'current/src/campusai/rag/__init__.py'))})


def test_snapshot_rejects_a_foreign_namespace_path(tmp_path):
    with pytest.raises(ValueError, match='mixed_candidate_package_path'):
        assert_module_origins(tmp_path / 'snapshot', {'campusai': SimpleNamespace(
            __path__=[str(tmp_path / 'current/src/campusai')])})


def test_snapshot_rejects_modified_source(tmp_path):
    source = tmp_path / 'snapshot'
    (source / 'src').mkdir(parents=True)
    (source / 'src/runtime.py').write_text('changed', encoding='utf-8')
    with pytest.raises(ValueError, match='snapshot_runtime_pin_mismatch'):
        verified_hashes(source, {})
