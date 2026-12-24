"""The slow requests again, without a model: python test_tools.py

Each case calls the tool the way the agent would, then reads the shelf. Takes under half a minute and costs nothing.
"""
import concurrent.futures, subprocess, sys, time
import httpx, sentry_sdk
import spans, tools_v1, tools_v2, tools_v3
from shelf import SLOW

RUN = "test"


def rows(conversation):
    r = httpx.post(tools_v1.BASE + "/mine", json={"member": "1"}, headers={"X-Conversation": conversation}, timeout=30)
    return r.json()["reservations"]


def call(v, conversation, name, **args):
    ctx = dict(span=spans.span("gen_ai.execute_tool", name), member="1", conversation=conversation, common={})
    try: return v.TOOLS[name][0](ctx, **args)
    except Exception as e: return type(e).__name__
    finally: ctx["span"].end()


def one(v, plan):
    """Returns what the tool said and how many rows are on the shelf after one call."""
    what, item, day = plan
    c = f"{v.__name__}-{what}-{item}-{day}"
    if what == "reserve": said = call(v, c, "reserve", item=item, day=day)
    else: said = call(v, c, "cancel", code=call(v, c, "reserve", item=item, day=day)["code"])
    return v.__name__, what, item, SLOW[plan][0], said, len(rows(c))


if __name__ == "__main__":
    spans.setup("desk", RUN)
    server = subprocess.Popen([sys.executable, "shelf.py", RUN, "18510"], cwd=spans.HERE)
    try:
        time.sleep(4)
        with concurrent.futures.ThreadPoolExecutor(20) as pool:
            jobs = [pool.submit(one, v, p) for v in (tools_v1, tools_v2, tools_v3) for p in SLOW]
            results = [j.result() for j in jobs]
        wrong = 0
        for name, what, item, luck, said, n in results:
            saved = 0 if what == "cancel" else 1
            if name == "tools_v3": good = isinstance(said, dict) and n == saved          # answered, and done exactly once
            else: good = said in ("ReadTimeout", "OutcomeUnknown") and n == (0 if luck == "lost" else saved)
            wrong += not good
            print("ok " if good else "BAD", name, what, item, f"({luck})", "->", said if isinstance(said, str) else "answered", "| rows on the shelf:", n)
        print("all good" if not wrong else f"{wrong} wrong"); sys.exit(bool(wrong))
    finally:
        server.kill()
