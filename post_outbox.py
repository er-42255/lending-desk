"""Send the kept envelopes to Sentry with their original times:

    set SENTRY_DSN=...
    python post_outbox.py v1-a v2-a v3-a

The body of every envelope is sent byte for byte. In the header, the project key and the sending time are filled in.
An envelope that was accepted moves to outbox/<run>/<service>/sent, so running this twice does not send it twice.
"""
import datetime, json, os, sys
import httpx
from sentry_sdk.utils import Dsn
from spans import HERE


def send(runs):
    dsn = Dsn(os.environ["SENTRY_DSN"])
    auth = dsn.to_auth("lending-desk/1.0")
    headers = {"X-Sentry-Auth": auth.to_header(), "Content-Type": "application/x-sentry-envelope"}
    with httpx.Client(timeout=30, headers=headers) as web:
        for run in runs:
            for box in sorted(p for p in (HERE / "outbox" / run).iterdir() if p.is_dir()):
                (box / "sent").mkdir(exist_ok=True)
                files = sorted(box.glob("*.envelope"))
                for f in files:
                    first, _, body = f.read_bytes().partition(b"\n")
                    head = json.loads(first)
                    head["sent_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
                    if "trace" in head: head["trace"]["public_key"] = dsn.public_key
                    web.post(auth.get_api_url(), content=json.dumps(head).encode() + b"\n" + body).raise_for_status()
                    f.rename(box / "sent" / f.name)
                print(run, box.name, len(files), "envelopes sent")


if __name__ == "__main__":
    send(sys.argv[1:])
