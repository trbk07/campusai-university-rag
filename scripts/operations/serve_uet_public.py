"""Bounded single-process UET WSGI server, private behind one TLS proxy.

This entrypoint does not provision hosting or assert release acceptance. Keep
the bind address on loopback, or in a private container network with firewall
restrictions. Do not publish its plain HTTP socket to the Internet.
"""
import argparse
from ipaddress import ip_address
import os
from pathlib import Path
import signal

from .uet_public import build_public_application


def server_options(bind, port):
    address = ip_address(bind)
    if not (address.is_loopback or address.is_private or address.is_unspecified):
        raise ValueError('private_backend_bind_required')
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError('unprivileged_backend_port_required')
    return dict(host=bind, port=port, threads=4, connection_limit=32, backlog=32,
        max_request_header_size=8192, max_request_body_size=16 * 1024,
        channel_timeout=20, cleanup_interval=5, channel_request_lookahead=0,
        expose_tracebacks=False, ident='',
        # Middleware must see the socket peer before interpreting forwarded
        # headers. Never let Waitress replace REMOTE_ADDR from an untrusted XFF.
        trusted_proxy=None, trusted_proxy_headers=set(),
        clear_untrusted_proxy_headers=False)


def _env_int(name, default=None):
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return int(raw.strip())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path,
        default=Path(os.environ['CAMPUSAI_PUBLIC_INDEX']) if os.environ.get('CAMPUSAI_PUBLIC_INDEX') else None)
    parser.add_argument('--state-root', type=Path,
        default=Path(os.environ['CAMPUSAI_STATE_ROOT']) if os.environ.get('CAMPUSAI_STATE_ROOT') else None)
    parser.add_argument('--host',
        default=(os.environ.get('CAMPUSAI_PUBLIC_HOST') or os.environ.get('RENDER_EXTERNAL_HOSTNAME') or '').strip() or None,
        help='Exact HTTPS backend authority')
    parser.add_argument('--origin',
        default=(os.environ.get('CAMPUSAI_PUBLIC_ORIGIN') or '').strip() or None,
        help='Exact HTTPS frontend origin')
    parser.add_argument('--trusted-proxy',
        default=(os.environ.get('CAMPUSAI_TRUSTED_PROXY') or '').strip() or None,
        help='Trusted TLS proxy IP or comma-separated private CIDR allowlist')
    parser.add_argument('--trusted-proxy-hops', type=int,
        default=_env_int('CAMPUSAI_TRUSTED_PROXY_HOPS', 1))
    parser.add_argument('--client-ip-header',
        default=(os.environ.get('CAMPUSAI_CLIENT_IP_HEADER') or '').strip() or None)
    parser.add_argument('--staging-token',
        default=(os.environ.get('CAMPUSAI_STAGING_TOKEN') or '').strip() or None)
    parser.add_argument('--daily-limit', type=int,
        default=_env_int('CAMPUSAI_PUBLIC_DAILY_LIMIT'))
    parser.add_argument('--global-rpm', type=int, default=_env_int('CAMPUSAI_PUBLIC_GLOBAL_RPM', 15))
    parser.add_argument('--client-rpm', type=int, default=_env_int('CAMPUSAI_PUBLIC_CLIENT_RPM', 12))
    parser.add_argument('--bind', default=(os.environ.get('CAMPUSAI_PUBLIC_BIND') or '').strip() or '127.0.0.1')
    parser.add_argument('--port', type=int, default=_env_int('PORT', 8000))
    args = parser.parse_args(argv)
    missing = [name for name, val in (
        ('--index', args.index), ('--state-root', args.state_root), ('--host', args.host),
        ('--origin', args.origin), ('--trusted-proxy', args.trusted_proxy),
        ('--daily-limit', args.daily_limit),
    ) if val is None]
    if missing:
        parser.error('missing required arguments/env vars: ' + ', '.join(missing))
    options = server_options(args.bind, args.port)
    if not args.state_root.is_absolute() or not args.index.is_absolute():
        raise ValueError('absolute_index_and_persistent_state_required')
    if (os.environ.get('QUOTA_STORE_URL') or '').strip():
        args.state_root.mkdir(parents=True, exist_ok=True)
    # Explicitly configured, preloaded assets only; no startup downloads/fallback.
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    from .local_state import configure_cpu_budget
    configure_cpu_budget(os.environ)
    # Import before model construction so a missing server extra fails early.
    from waitress import serve
    app, close = build_public_application(args.index, state_root=args.state_root,
        host=args.host, origin=args.origin, trusted_proxy=args.trusted_proxy,
        daily_limit=args.daily_limit, global_rpm=args.global_rpm, client_rpm=args.client_rpm,
        trusted_proxy_hops=args.trusted_proxy_hops, client_ip_header=args.client_ip_header,
        staging_token=args.staging_token)
    previous = signal.getsignal(signal.SIGTERM)
    def terminate(*_):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, terminate)
    try:
        serve(app, **options)
    finally:
        signal.signal(signal.SIGTERM, previous)
        close()


if __name__ == '__main__':
    main()
