"""Sentry setup and the four kinds of span used here. Both processes (desk.py and shelf.py) import this file.

SENTRY_DSN set:   spans go to Sentry as they finish.
SENTRY_DSN unset: the same envelopes are kept in outbox/ and post_outbox.py sends them later with their original times.
"""
import json, os, pathlib, time
import sentry_sdk
from sentry_sdk.transport import Transport

HERE = pathlib.Path(__file__).parent


class Outbox(Transport):
    box = None

    def capture_envelope(self, envelope):
        self.box.mkdir(parents=True, exist_ok=True)
        (self.box / f"{time.time_ns()}.envelope").write_bytes(envelope.serialize())


def setup(service, run):
    dsn = os.environ.get("SENTRY_DSN")
    Outbox.box = HERE / "outbox" / run / service
    sentry_sdk.init(dsn=dsn or "https://outbox@localhost/1", transport=None if dsn else Outbox,
                    release=f"{service}@{run}", environment="lab", server_name=service, traces_sample_rate=1.0,
                    default_integrations=False, auto_enabling_integrations=False)


def text(value, limit=2000):
    return (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))[:limit]


def span(op, name, parent=None, start=None, **attrs):
    """parent=None starts a new trace root (or continues the incoming one on the server)."""
    a = {"sentry.op": op, **{k.replace("__", "."): v for k, v in attrs.items()}}
    return sentry_sdk.start_span(name=name, parent_span=parent, active=False, start_timestamp=start, attributes=a)


def fail(s, kind, message):
    s.status = "error"
    s.set_attribute("error.type", kind)
    s.set_attribute("sentry.status.message", message[:300])


def header(s):
    return {"sentry-trace": f"{s.trace_id}-{s.span_id}-1"}
