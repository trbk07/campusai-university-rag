"""Construct guarded UET WSGI for a separately provisioned production server.

No listening socket, account creation or deployment is performed here. The TLS
proxy must preserve Host, overwrite X-Forwarded-For with one client IP, and set
X-Forwarded-Proto itself. Keep the backend reachable only by this trusted proxy.
"""
import json
import os

from campusai.deployment.uet_admission import DurableQueryAdmission
from campusai.deployment.uet_ingress import public_uet_ingress
from campusai.llm.quota_store import (
    QuotaStoreUnavailable,
    RemoteKVQuotaStore,
    build_quota_store_from_env,
    is_ephemeral_host_required,
)
from .serve_uet import build_application


def build_public_application(index, *, state_root, host, origin, trusted_proxy,
                             daily_limit, global_rpm=15, client_rpm=12,
                             trusted_proxy_hops=1, client_ip_header=None,
                             staging_token=None):
    store = build_quota_store_from_env(os.environ, admission_root=state_root)
    if is_ephemeral_host_required(os.environ) and not isinstance(store, RemoteKVQuotaStore):
        raise QuotaStoreUnavailable("RemoteKVQuotaStore is mandatory on ephemeral hosts")
    admission = DurableQueryAdmission(
        None if isinstance(store, RemoteKVQuotaStore) else state_root,
        daily_limit=daily_limit,
        global_rpm=global_rpm,
        client_rpm=client_rpm,
        store=store if isinstance(store, RemoteKVQuotaStore) else None,
    )
    ingress_kwargs = dict(
        host=host,
        origin=origin,
        trusted_proxy=trusted_proxy,
        trusted_proxy_hops=trusted_proxy_hops,
        client_ip_header=client_ip_header,
        staging_token=staging_token,
    )
    # Validate ingress before loading assets or constructing the provider client.
    public_uet_ingress(None, admission, **ingress_kwargs)

    def log_identity(identity):
        print("CAMPUSAI_UET_RUNTIME_IDENTITY=" + json.dumps(identity, sort_keys=True), flush=True)

    app, close = build_application(index, state_root=state_root, preload_encoder=True,
                                   report_identity=log_identity)
    try:
        return public_uet_ingress(app, admission, **ingress_kwargs), close
    except BaseException:
        close()
        raise
