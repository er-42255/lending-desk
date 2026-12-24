"""Version 3: every change carries a key, so the tool itself can send it again. The model never has to decide."""
import uuid
import httpx
import tools_v1 as v1
import tools_v2 as v2

TRIES = 3


def once(ctx, path, **body):
    """Same key on every try. If the shelf has already done this one, it repeats its first answer instead of doing it twice."""
    key = uuid.uuid4().hex
    for n in range(1, TRIES + 1):
        ctx["span"].set_attribute("tool.tries", n)
        try: return v1.post(ctx, path, key=key, **body)
        except httpx.TimeoutException: pass
    raise v2.OutcomeUnknown(v2.UNKNOWN)


def reserve(ctx, item, day, quantity=1): return once(ctx, "/reserve", member=ctx["member"], item=item, day=day, quantity=quantity)
def cancel(ctx, code): return once(ctx, "/cancel", member=ctx["member"], code=code)


TOOLS = {**v2.TOOLS, "reserve": (reserve, *v1.TOOLS["reserve"][1:]), "cancel": (cancel, *v1.TOOLS["cancel"][1:])}
SYSTEM = v1.SYSTEM
