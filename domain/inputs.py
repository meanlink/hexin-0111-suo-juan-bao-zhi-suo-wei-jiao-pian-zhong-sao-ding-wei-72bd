"""Boundary validation for command bodies and required business records."""
from math import isfinite
from unicodedata import normalize

from runtime.errors import BusinessError


def fail(message, status=409, code="business_rule"):
    raise BusinessError(message, status, code=code)


def text(body, key, maximum=160):
    raw = body.get(key)
    if not isinstance(raw, str):
        fail(f"{key} requires text", 400, "invalid_input")
    value = normalize("NFKC", raw).strip()
    if not value or len(value) > maximum or any(ord(c) < 32 for c in value):
        fail(f"{key} contains invalid text", 400, "invalid_input")
    return value


def optional_text(body, key, default):
    return text(body, key) if key in body else default


def number(body, key, minimum, maximum):
    value = body.get(key)
    if type(value) not in (int, float) or not minimum <= value <= maximum or not isfinite(value):
        fail(f"{key} outside [{minimum}, {maximum}]", 400, "invalid_input")
    return value


def integer(body, key, minimum=0, maximum=10**9):
    value = body.get(key)
    if type(value) is not int or not minimum <= value <= maximum:
        fail(f"{key} requires an integer within [{minimum}, {maximum}]", 400, "invalid_input")
    return value


def one(conn, query, params, message="Business record unavailable"):
    row = conn.execute(query, params).fetchone()
    if row is None:
        fail(message, 404, "missing_record")
    return row


def rows(conn, query, params=()):
    return [dict(row) for row in conn.execute(query, params)]
