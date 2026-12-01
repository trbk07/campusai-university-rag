"""Dependency-light HTTP primitives shared by UET and document adapters."""
import json
from pathlib import Path

from .request_timings import timed_stage

STATIC = Path(__file__).with_name("ui")
_MEDIA_IMG_CSP = (
    "'self' data: https://uet.vnu.edu.vn https://tuyensinh.uet.vnu.edu.vn "
    "https://fit.uet.vnu.edu.vn https://fet.uet.vnu.edu.vn https://fema.uet.vnu.edu.vn "
    "https://vnu.edu.vn https://www.vnu.edu.vn "
    "https://2679558515.e.cdneverest.net https://2489013871.e.cdneverest.net"
)
SECURITY_HEADERS = [("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "same-origin"),
    ("Cache-Control", "no-store"), ("X-Frame-Options", "SAMEORIGIN"),
    ("Content-Security-Policy", f"default-src 'self'; script-src 'self'; style-src 'self'; img-src {_MEDIA_IMG_CSP}; frame-src 'self'; object-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'")]


class WebError(ValueError):
    def __init__(self, code: str, status: int = 400, retry_after_seconds=None):
        self.code, self.status = code, status
        self.retry_after_seconds = retry_after_seconds
        super().__init__(code)


def _bytes_response(body, start_response, content_type, status=200, extra=()):
    start_response(f"{status} {'OK' if status < 400 else 'Error'}", [
        ("Content-Type", content_type), ("Content-Length", str(len(body))), *SECURITY_HEADERS, *extra])
    return [body]


def _read(environ, maximum):
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError as error:
        raise WebError("invalid_body") from error
    if length > maximum:
        raise WebError("upload_too_large", 413)
    if length <= 0:
        raise WebError("invalid_body")
    body = environ["wsgi.input"].read(length)
    if len(body) != length:
        raise WebError("invalid_body")
    return body


@timed_stage("serialization")
def _json_response(value, start_response, status=200, extra=()):
    return _bytes_response(json.dumps(value, ensure_ascii=False).encode("utf-8"), start_response,
                           "application/json; charset=utf-8", status, extra)
