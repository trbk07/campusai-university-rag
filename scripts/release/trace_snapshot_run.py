"""Run the retained HTTP collector against explicitly pinned historical code.

Only source selection and provenance differ. Questions, observations, locks,
provider configuration, ranking and grading are not changed by this wrapper.
An owner authorization is still required by the underlying collector.
"""
import argparse
import json
from pathlib import Path
import sys

from . import trace_three_school_run as collector


def verified_hashes(source_root, expected):
    actual = collector_original_hashes(source_root)
    if actual != expected:
        raise ValueError('snapshot_runtime_pin_mismatch')
    return actual


def assert_module_origins(source_root, modules=None):
    allowed = (Path(source_root).resolve() / 'src').resolve()
    origins = {}
    for name, module in (sys.modules if modules is None else modules).copy().items():
        if name != 'campusai' and not name.startswith('campusai.'):
            continue
        origin = getattr(module, '__file__', None)
        if origin:
            path = Path(origin).resolve()
            if not path.is_relative_to(allowed):
                raise ValueError('mixed_candidate_module_origin')
            origins[name] = str(path)
        for location in getattr(module, '__path__', ()):
            if not Path(location).resolve().is_relative_to(allowed):
                raise ValueError('mixed_candidate_package_path')
    return origins


collector_original_hashes = collector.runtime_hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument('--runtime-root', type=Path, required=True)
    parser.add_argument('--runtime-pin', type=Path, required=True)
    parser.add_argument('--workspace-pin', type=Path, required=True)
    parser.add_argument('--verify-only', action='store_true')
    args, remaining = parser.parse_known_args()
    workspace = Path.cwd().resolve()
    source = args.runtime_root.resolve()
    if not source.is_relative_to(workspace / 'evaluation'):
        raise ValueError('snapshot_outside_evaluation_workspace')
    if '--candidate-pin' in remaining:
        raise ValueError('candidate_pin_is_supplied_by_snapshot_wrapper')
    expected = json.loads(args.runtime_pin.read_text(encoding='utf-8'))['runtime_files_sha256']
    workspace_expected = json.loads(args.workspace_pin.read_text(encoding='utf-8'))['runtime_files_sha256']
    verified_hashes(source, expected)
    if collector_original_hashes(workspace) != workspace_expected:
        raise ValueError('workspace_pin_mismatch')
    # Serving configuration still comes from the workspace. It must be the
    # same pinned configuration as the historical source; secrets are never
    # copied or printed by this wrapper.
    for name in expected:
        if Path(name).suffix == '.yaml' and collector.sha(workspace / name) != expected[name]:
            raise ValueError('historical_configuration_mismatch')
    assert_module_origins(source)
    sys.path.insert(0, str(source / 'src'))
    import campusai
    from campusai.rag.cache import GROUNDING_POLICY_VERSION
    origins = assert_module_origins(source)
    wrapper_sha = collector.sha(Path(__file__))
    collector_sha = collector.sha(Path(collector.__file__))

    def frozen_runtime_hashes(root):
        if Path(root).resolve() != workspace:
            raise ValueError('unexpected_collector_workspace')
        if (collector.sha(Path(__file__)) != wrapper_sha
                or collector.sha(Path(collector.__file__)) != collector_sha):
            raise ValueError('collector_changed_during_execution')
        if collector_original_hashes(workspace) != workspace_expected:
            raise ValueError('workspace_changed_during_execution')
        assert_module_origins(source)
        return verified_hashes(source, expected)

    original_save = collector.save

    def provenance_save(path, value):
        if Path(path).name == 'manifest.json' and value.get('prediction_kind') == 'real_application_http':
            if value['runtime_files_sha256'] != expected:
                raise ValueError('manifest_runtime_mismatch')
            if (value['provider'], value['model']) != ('gemini', 'gemini-3.5-flash-lite'):
                raise ValueError('authorized_provider_profile_mismatch')
            value.update(execution_runtime_root=str(source), execution_policy=GROUNDING_POLICY_VERSION,
                execution_wrapper_sha256=wrapper_sha, original_collector_sha256=collector_sha,
                workspace_runtime_files_sha256=workspace_expected,
                imported_candidate_modules=assert_module_origins(source),
                source_selection_only_no_prediction_or_ranking_override=True)
        original_save(path, value)

    if args.verify_only:
        print(json.dumps({'runtime_files': len(expected), 'policy': GROUNDING_POLICY_VERSION,
            'source_root': str(source), 'verified_module_origins': len(origins),
            'question_requests': 0, 'collector_sha256': collector_sha, 'wrapper_sha256': wrapper_sha}))
        return
    collector.runtime_hashes = frozen_runtime_hashes
    collector.save = provenance_save
    sys.argv = [str(Path(collector.__file__)), *remaining, '--candidate-pin', str(args.runtime_pin)]
    collector.main()
    frozen_runtime_hashes(workspace)


if __name__ == '__main__':
    main()
