"""Construct guarded UET WSGI for a separately provisioned production server.

No listening socket, account creation or deployment is performed here. The TLS
proxy must preserve Host, overwrite X-Forwarded-For with one client IP, and set
X-Forwarded-Proto itself. Keep the backend reachable only by this trusted proxy.
"""
from campusai.deployment.uet_admission import DurableQueryAdmission
from campusai.deployment.uet_ingress import public_uet_ingress
from .serve_uet import build_application


def build_public_application(index, *, state_root, host, origin, trusted_proxy,
                             daily_limit, global_rpm=10, client_rpm=5):
    admission = DurableQueryAdmission(state_root, daily_limit=daily_limit,
                                      global_rpm=global_rpm, client_rpm=client_rpm)
    # Validate ingress before loading assets or constructing the provider client.
    public_uet_ingress(None, admission, host=host, origin=origin, trusted_proxy=trusted_proxy)
    app, close = build_application(index, state_root=state_root, preload_encoder=True)
    try:
        return public_uet_ingress(app, admission, host=host, origin=origin,
                                  trusted_proxy=trusted_proxy), close
    except BaseException:
        close()
        raise
