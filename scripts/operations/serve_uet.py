"""Run the read-only UET backend over the existing loopback server."""

import argparse
import math
import os
from pathlib import Path

from campusai.deployment.local_server import make_local_server
from campusai.llm.factory import create_llm
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.retrieval.model_runtime import retrieval_runtime
from campusai.uet_web import make_uet_wsgi_app

from .encoder_assets import configure_encoder, verify_encoder


def build_application(index, *, state_root=None, preload_encoder=False):
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ)
    env.setdefault("CAMPUSAI_MODEL_CACHE", str(root / "models"))
    configure_encoder(root, env)
    encoder = verify_encoder(env)
    model = env["CAMPUSAI_DENSE_MODEL"]
    revision = env["CAMPUSAI_DENSE_REVISION"]
    bm25 = BM25Index.load(index / "bm25.json")
    dense = DenseIndex.load(index / "dense.json", expected_model_name=model,
                            expected_model_revision=revision)
    retrieval_runtime().register_encoder_snapshot(
        model, revision, encoder, env["CAMPUSAI_DENSE_MANIFEST_SHA256"]
    )
    if preload_encoder:
        # A startup probe is local encoding only, never an admissions question
        # or provider call. Fail before the public server binds/readiness opens.
        vector = dense.encode_query('CampusAI startup readiness check')
        if (len(vector) != dense.manifest['embedding_dimension']
                or not all(math.isfinite(value) for value in vector)):
            raise ValueError('preloaded_encoder_dimension_or_values_invalid')
    # UET uses the same fixed primary as measured native evaluation. Optional
    # workstation credentials must not silently enable cross-provider routing.
    env["CAMPUSAI_MULTI_PROVIDER"] = "false"
    llm = create_llm(root / "configs" / "free_llm.yaml", environ=env, state_root=state_root)
    try:
        return make_uet_wsgi_app(bm25, dense, llm), llm.close
    except BaseException:
        llm.close()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    app, close = build_application(args.index)
    try:
        with make_local_server("127.0.0.1", args.port, app) as server:
            print(f"CampusAI UET listening on http://127.0.0.1:{args.port}", flush=True)
            server.serve_forever()
    finally:
        close()


if __name__ == "__main__":
    main()
