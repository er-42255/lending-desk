"""Version 2: same limit, but the timeout is described honestly and the agent can read back what is booked."""
import httpx
import tools_v1 as v1

UNKNOWN = ("No reply after 5 seconds. The request was sent, so it may have gone through or it may not. "
           "Look at my_bookings before you send it again.")


class OutcomeUnknown(Exception):
    pass


def post(ctx, path, **body):
    try: return v1.post(ctx, path, **body)
    except httpx.TimeoutException: raise OutcomeUnknown(UNKNOWN) from None


def reserve(ctx, item, day, quantity=1): return post(ctx, "/reserve", member=ctx["member"], item=item, day=day, quantity=quantity)
def cancel(ctx, code): return post(ctx, "/cancel", member=ctx["member"], code=code)
def my_bookings(ctx): return post(ctx, "/mine", member=ctx["member"])


TOOLS = {
    "check_item": v1.TOOLS["check_item"],
    "reserve": (reserve, *v1.TOOLS["reserve"][1:]),
    "cancel": (cancel, *v1.TOOLS["cancel"][1:]),
    "my_bookings": (my_bookings, "Everything booked for this member right now, with pickup codes.", v1.obj()),
}
SYSTEM = v1.SYSTEM
