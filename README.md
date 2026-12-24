# Lending Desk

An agent at the front desk of a tool library, traced with Sentry together with the service it books from.
The tool can time out while the booking goes through. The trace shows both sides.

**What is real:** the model calls, the two programs, the times and the token counts.
**What is made up:** the library, its six members, and the slow slip printer (`SLOW` in `shelf.py`).

## Run it

You need Python 3.10 or later and a working Claude Code login or an Anthropic API key.

    pip install -r requirements.txt
    python shelf.py my-run 18510          # first terminal
    python desk.py v1 my-run              # second terminal: v1, v2 or v3

Use a new run name each time. Set `SENTRY_DSN` in both terminals to send spans as they finish. Without it they are kept in `outbox/`, and `python post_outbox.py my-run` sends them later with their original times.

## Files

| File | What it does |
|---|---|
| `desk.py` | the agent, its spans, and the check at the end of a conversation |
| `shelf.py` | the reservation service, which continues the same trace |
| `spans.py` | Sentry setup used by both |
| `tools_v1.py` | a timeout reaches the model as a raw exception |
| `tools_v2.py` | the timeout is described as unknown, and `my_bookings` is added |
| `tools_v3.py` | each change carries a key, and the tool repeats it safely |
| `people.py` | six members, their messages, and the shelf each should leave behind |
| `runs/` | every recorded run, from the desk (`<member>.json`) and the shelf (`shelf.jsonl`) |
| `test_tools.py` | all eight slow requests against each version of the tools, without a model |
| `build_demo.py` | makes `docs/index.html` from recorded runs |

`shelf_right` means the reservations match the list in `people.py`. `unreported` counts reservations whose code is missing from the agent's last answer.

MIT license.
