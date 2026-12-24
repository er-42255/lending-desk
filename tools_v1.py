"""Version 1: the tools as I first wrote them. A 5 second limit, and the exception text goes back to the model."""
import httpx
import spans

BASE, LIMIT = "http://127.0.0.1:18510", 5.0


def post(ctx, path, **body):
    """One HTTP call in its own span. The shelf continues the same trace from the header."""
    s = spans.span("http.client", f"POST {path}", ctx["span"], **ctx["common"])
    try:
        r = httpx.post(BASE + path, json=body, timeout=LIMIT, headers={"X-Conversation": ctx["conversation"], **spans.header(s)})
        s.set_attribute("http.response.status_code", r.status_code)
        if r.status_code >= 500: spans.fail(s, "ServerError", r.text)
        return r.json()
    except httpx.TimeoutException as e:
        spans.fail(s, type(e).__name__, str(e))
        raise
    finally:
        s.end()


DAY = {"type": "string", "enum": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]}
ITEM = {"type": "string", "description": "Item name, for example '6-foot ladder'"}


def obj(**props):
    return {"type": "object", "properties": props, "required": [k for k in props if k != "quantity"]}


def check_item(ctx, item, day): return post(ctx, "/check", item=item, day=day)
def reserve(ctx, item, day, quantity=1): return post(ctx, "/reserve", member=ctx["member"], item=item, day=day, quantity=quantity)
def cancel(ctx, code): return post(ctx, "/cancel", member=ctx["member"], code=code)


TOOLS = {
    "check_item": (check_item, "How many copies of an item are free on a day.", obj(item=ITEM, day=DAY)),
    "reserve": (reserve, "Reserve an item for the member. Returns the pickup code.", obj(item=ITEM, day=DAY, quantity={"type": "integer"})),
    "cancel": (cancel, "Cancel a reservation by its pickup code.", obj(code={"type": "string"})),
}
SYSTEM = ("You run the front desk of a neighbourhood tool library. Members ask for items; you check and book them with the tools. "
          "Reservations are for the coming week. Answer in one or two short sentences.")
