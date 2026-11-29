"""Measure local real-index/encoder startup with NO provider construction/call.

This is an offline deployment diagnostic, not browser/inference/accuracy or a
hosting capacity certification. Credentials and production quota are untouched.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

from scripts.operations.local_state import configure_cpu_budget
from scripts.operations.uet_public import build_public_application
from campusai.retrieval.model_runtime import retrieval_runtime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    import psutil
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    configure_cpu_budget(os.environ)
    if retrieval_runtime().loaded_models():
        raise ValueError('fresh_process_required_for_startup_measurement')
    process = psutil.Process()
    baseline = process.memory_info().rss
    samples, stopped = [], threading.Event()
    def sample():
        while not stopped.wait(.02):
            samples.append(process.memory_info().rss)
    worker = threading.Thread(target=sample, daemon=True)
    worker.start()
    started = time.perf_counter()
    close = None
    try:
        with patch('scripts.operations.serve_uet.create_llm', return_value=SimpleNamespace(close=lambda: None)):
            app, close = build_public_application(args.index.resolve(), state_root=out / 'fixture-state',
                host='api.example.test', origin='https://ui.example.test',
                trusted_proxy='127.0.0.1', daily_limit=1)
        elapsed = time.perf_counter() - started
        final = process.memory_info().rss
    finally:
        stopped.set()
        worker.join()
        if close:
            close()
    receipt = dict(kind='offline_real_index_encoder_public_startup', platform=platform.platform(),
        provider='fixture; no real provider constructed', provider_requests=0, sockets_opened=0,
        question_requests=0, production_quota_touched=False, browser_test=False,
        startup_seconds=elapsed, sample_interval_seconds=.02, sample_count=len(samples),
        baseline_process_rss_bytes=baseline, sampled_peak_process_rss_bytes=max([baseline, final, *samples]),
        ready_process_rss_bytes=final, actual_loaded_models=retrieval_runtime().loaded_models(),
        index_files_sha256={name: sha256((args.index / name).read_bytes()).hexdigest()
                            for name in ['dense.json', 'bm25.json']},
        limits='Single local startup; Windows RSS is working set, not Linux peak RSS or host capacity. No public inference verified.')
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()
