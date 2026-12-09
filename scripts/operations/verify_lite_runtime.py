"""Measure actual Lite startup/imports with no provider or admissions request."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expect-snapshot")
    args = parser.parse_args()
    started = time.perf_counter()
    from unittest.mock import patch
    from scripts.operations import serve_uet

    class NoProvider:
        def generate_json(self, *args, **kwargs):
            raise AssertionError("provider_call_forbidden_in_startup_measurement")

        def close(self):
            pass

    os.environ["CAMPUSAI_UET_RETRIEVAL_PROFILE"] = "uet-lite-bm25"
    identities = []
    with patch.object(serve_uet, "create_llm", return_value=NoProvider()):
        app, close = serve_uet.build_application(args.index, preload_encoder=True, report_identity=identities.append)
    elapsed = time.perf_counter() - started
    try:
        captured = []
        response = b"".join(app({"REQUEST_METHOD": "GET", "PATH_INFO": "/ready"},
                                 lambda status, headers: captured.append(status)))
        readiness = json.loads(response)
        assert captured == ["200 OK"] and readiness["status"] == "ready"
        if args.expect_snapshot:
            assert readiness["snapshot"] == args.expect_snapshot
    finally:
        close()
    forbidden = ("torch", "transformers", "sentence_transformers", "nvidia", "bgem3")
    modules = sorted(name for name in sys.modules if any(name.split('.')[0].lower() == p for p in forbidden))
    distributions = {d.metadata['Name']:d.version for d in importlib.metadata.distributions()}
    bad_packages = [name for name in distributions if any(name.lower().replace('-', '_').startswith(p) for p in forbidden)]
    status = dict(line.split(':', 1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    rss = int(status['VmRSS'].split()[0]) * 1024
    peak = int(status['VmHWM'].split()[0]) * 1024
    cgroup = {name: Path('/sys/fs/cgroup', name).read_text().strip()
              for name in ('memory.max', 'memory.peak', 'memory.events', 'cpu.max')}
    assert cgroup['memory.max'] == str(512 * 1024**2)
    quota, period = map(int, cgroup['cpu.max'].split())
    assert quota == period
    assert os.geteuid() == 10001
    assert not modules and not bad_packages
    charged_peak = int(cgroup['memory.peak'])
    resource_pass = elapsed <= 5 and peak < 300 * 1024**2 and charged_peak < 300 * 1024**2
    root = Path(__file__).resolve().parents[2]
    bound = [root/'configs/uet_lite_bm25.yaml', root/'requirements-lite.txt',
             root/'Dockerfile.lite', *root.glob('src/campusai/**/*.py'),
             *root.glob('scripts/operations/*.py')]
    receipt = dict(kind='uet_lite_actual_linux_container_startup', recorded_utc=datetime.now(timezone.utc).isoformat(),
                   source_commit=os.environ.get('CAMPUSAI_MEASUREMENT_SOURCE_SHA'),
                   deployment_profile='uet-lite-bm25', snapshot=readiness["snapshot"],
                   runtime_identity=identities[0],
                   gate='PASS' if resource_pass else 'NOT_MET',
                   startup_seconds=elapsed, process_rss_bytes=rss, process_peak_rss_bytes=peak,
                   cgroup=cgroup, forbidden_loaded_modules=modules, forbidden_installed_distributions=bad_packages,
                   installed_distributions=distributions, uid=os.geteuid(), provider_constructed=False,
                   total_provider_calls=0, native_questions=0, browser_sessions=0,
                   code_sha256={p.relative_to(root).as_posix():sha256(p.read_bytes()).hexdigest() for p in bound},
                   limitation='Startup and in-process readiness only; provider constructor patched. Not inference RAM, public-host cold start, hosting entitlement or security acceptance.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
    print('CAMPUSAI_LITE_RUNTIME=' + json.dumps(receipt, sort_keys=True))
    compact = {key:value for key,value in receipt.items() if key != 'code_sha256'}
    compact['receipt_sha256'] = sha256(args.output.read_bytes()).hexdigest()
    print('::notice title=CampusAI Lite runtime::' + json.dumps(compact, sort_keys=True))
    if not resource_pass:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
