"""Build docs/index.html from recorded runs:  python build_demo.py v1-a v2-a v3-a (needs outbox/)

The timelines are read from the span envelopes that went to Sentry, so the page and Sentry show the same times.
"""
import json, pathlib, sys
from people import PEOPLE
from spans import HERE


def recorded_spans(run):
    traces = {}
    for f in sorted((HERE / "outbox" / run).rglob("*.envelope")):
        lines = f.read_bytes().split(b"\n")
        service = f.relative_to(HERE / "outbox" / run).parts[0]
        for i in range(2, len(lines), 2):
            if not lines[i].strip(): continue
            for s in json.loads(lines[i]).get("items", []):
                a = {k: v["value"] for k, v in s["attributes"].items()}
                traces.setdefault(s["trace_id"], []).append(dict(at=service, op=a["sentry.op"], name=s["name"], start=s["start_timestamp"], end=s["end_timestamp"],
                                                                 bad=s["status"] == "error", args=a.get("gen_ai.tool.call.arguments"), out=a.get("gen_ai.tool.call.result"),
                                                                 again=bool(a.get("shelf.replayed"))))
    return traces


def build(runs):
    data = {}
    for run in runs:
        traces = recorded_spans(run)
        for who in [w for w in PEOPLE if all((HERE / "runs" / x / f"{w}.json").exists() for x in runs)]:
            r = json.loads((HERE / "runs" / run / f"{who}.json").read_text("utf-8"))
            last = r["turns"][-1]["answer"]
            turns = []
            for t in r["turns"]:
                spans = sorted(traces[t["trace"]], key=lambda s: (s["start"], -s["end"]))
                t0 = spans[0]["start"]
                turns.append(dict(q=t["question"], a=t["answer"], spans=[{**s, "start": round(s["start"] - t0, 2), "end": round(s["end"] - t0, 2)} for s in spans]))
            data.setdefault(who, []).append(dict(turns=turns, right=r["shelf_right"], shelf=[{**{k: x[k] for k in ("code", "item", "day", "quantity")}, "told": x["code"] in last} for x in r["shelf"]]))
    out = HERE / "docs"; out.mkdir(exist_ok=True)
    page = (HERE / "demo_template.html").read_text("utf-8").replace("/*DATA*/", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    (out / "index.html").write_text(page, "utf-8", newline="\n")
    print("docs/index.html", len(page) // 1024, "KB")


if __name__ == "__main__":
    build(sys.argv[1:])
