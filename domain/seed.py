"""Load the shift fixture and replay the work on its own database."""
import json
from pathlib import Path

from domain.commands import OPERATIONS
from runtime.errors import BusinessError

DATA = Path(__file__).resolve().parents[1] / "fixtures" / "day.json"


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))


def apply(conn, command, role, body):
    handler, roles = OPERATIONS[command]
    if role not in roles:
        raise BusinessError("Role cannot perform this command", 403, code="forbidden")
    return handler(conn, body, role)


def seed(conn):
    if not conn.execute("SELECT 1 FROM demo_manifest WHERE fixture='shift'").fetchone():
        for command, role, body in load()["intake"]:
            apply(conn, command, role, body)
        conn.execute("INSERT INTO demo_manifest(fixture) VALUES ('shift')")
    return {"fixture": "shift", "steps": len(load()["intake"])}


def demo(conn):
    output = {}
    for label, command, role, body, status, _ in load()["scenario"]:
        try:
            outcome = apply(conn, command, role, body)
            if status != 200:
                raise RuntimeError(f"{command} succeeded unexpectedly")
        except BusinessError as error:
            if error.status != status:
                raise
            outcome = error.payload()
        output[label] = outcome
    return output
