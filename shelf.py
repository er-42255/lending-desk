"""The shelf: a small HTTP service that keeps the reservations of a neighbourhood tool library.

    python shelf.py v1-a 18510

Saving a reservation is quick. Printing the pickup slip afterwards is sometimes slow, and the reply waits for the printer.
SLOW lists which reservations meet a slow printer, so every version of the agent gets the same bad luck.
"""
import json, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sentry_sdk
import spans

COPIES = {"6-foot ladder": 3, "cordless drill": 4, "carpet cleaner": 2, "pressure washer": 2, "folding table": 6,
          "projector": 2, "projector screen": 2, "sewing machine": 1, "wheelbarrow": 1, "rake": 5}
TAKEN = [("sewing machine", "Tue", 1)]                    # already lent to someone else
PRINTER = 8.0                                             # seconds, when it is slow
SLOW = {("reserve", "6-foot ladder", "Sat"): ["slow"], ("reserve", "carpet cleaner", "Mon"): ["slow"],
        ("reserve", "folding table", "Fri"): ["slow"], ("reserve", "projector", "Sat"): ["slow", "slow"],
        ("reserve", "sewing machine", "Wed"): ["slow"], ("reserve", "wheelbarrow", "Sun"): ["slow"],
        ("cancel", "rake", "Sun"): ["slow"],
        ("reserve", "pressure washer", "Fri"): ["lost"]}  # lost: hangs just as long, but nothing was saved

LOCK, DESKS = threading.Lock(), {}


class Desk:
    """One conversation's own copy of the shelf."""

    def __init__(self):
        self.rows, self.seen, self.done, self.n = [], {}, {}, 0

    def free(self, item, day):
        return COPIES[item] - sum(q for i, d, q in TAKEN if (i, d) == (item, day)) \
            - sum(r["quantity"] for r in self.rows if (r["item"], r["day"]) == (item, day))


class Handler(BaseHTTPRequestHandler):
    log_message = lambda *a: None

    def do_POST(self):
        got = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with LOCK:
            desk = DESKS.setdefault(self.headers["X-Conversation"], Desk())
        with sentry_sdk.isolation_scope():
            sentry_sdk.traces.continue_trace(dict(self.headers))
            top = spans.span("http.server", f"POST {self.path}", app__run=RUN, http__request__method="POST", url__path=self.path)
            t = time.time()
            try:
                code, body = getattr(self, self.path[1:])(desk, top, **got)
            except TypeError as e:
                code, body = 400, {"error": str(e)}
            top.set_attribute("http.response.status_code", code)
            if code >= 500: spans.fail(top, "ServerError", body["error"])
            top.end()
            with LOCK:
                LOG.write(json.dumps(dict(conversation=self.headers["X-Conversation"], trace=top.trace_id, path=self.path, got=got,
                                          start=t, end=time.time(), code=code, body=body)) + "\n"); LOG.flush()
        try:
            self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(body).encode())
        except OSError:
            pass                                          # the caller has already hung up

    def luck(self, desk, what, item, day):
        with LOCK:
            k = (what, item, day); n = desk.seen[k] = desk.seen.get(k, 0) + 1
        plan = SLOW.get(k, [])
        return plan[n - 1] if n <= len(plan) else "fast"

    def slip(self, top, luck):
        s = spans.span("shelf.print", "print pickup slip", top)
        time.sleep(PRINTER if luck == "slow" else 0.2); s.end()

    def check(self, desk, top, item, day):
        if item not in COPIES: return 404, {"error": f"no such item. Items: {', '.join(COPIES)}"}
        with LOCK: return 200, {"item": item, "day": day, "copies_free": desk.free(item, day)}

    def reserve(self, desk, top, member, item, day, quantity=1, key=None):
        if item not in COPIES: return 404, {"error": f"no such item. Items: {', '.join(COPIES)}"}
        if key and key in desk.done:                      # seen this request before: same answer, no new row
            top.set_attribute("shelf.replayed", True)
            return 200, desk.done[key]
        luck = self.luck(desk, "reserve", item, day)
        if luck == "lost":
            time.sleep(PRINTER); return 503, {"error": "reservation store unavailable"}
        s = spans.span("db.query", "insert reservation", top)
        with LOCK:
            if desk.free(item, day) < int(quantity):
                s.end(); return 409, {"error": f"not enough copies of {item} free on {day}"}
            desk.n += 1
            row = dict(code=f"{item[0].upper()}{day[0]}-{desk.n:02}{sum(map(ord, item + day)) % 90 + 10}", member=member, item=item, day=day, quantity=int(quantity))
            desk.rows.append(row)
            if key: desk.done[key] = row
        s.set_attribute("shelf.code", row["code"]); s.end()
        self.slip(top, luck)
        return 200, row

    def cancel(self, desk, top, member, code, key=None):
        with LOCK: row = next((r for r in desk.rows if r["code"] == code and r["member"] == member), None)
        if key and key in desk.done: return 200, desk.done[key]
        if not row: return 404, {"error": f"no reservation with code {code}"}
        s = spans.span("db.query", "delete reservation", top)
        with LOCK:
            desk.rows.remove(row); done = {"cancelled": code}
            if key: desk.done[key] = done
        s.end(); self.slip(top, self.luck(desk, "cancel", row["item"], row["day"]))
        return 200, done

    def mine(self, desk, top, member):
        with LOCK: return 200, {"reservations": [r for r in desk.rows if r["member"] == member]}


if __name__ == "__main__":
    RUN = sys.argv[1]
    spans.setup("shelf", RUN)
    (spans.HERE / "runs" / RUN).mkdir(parents=True, exist_ok=True)
    LOG = open(spans.HERE / "runs" / RUN / "shelf.jsonl", "a", encoding="utf-8")
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[2])), Handler).serve_forever()
