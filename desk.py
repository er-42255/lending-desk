"""Lending Desk: the agent at the front desk of a tool library.

    python shelf.py v1-a 18510          # first terminal
    python desk.py v1 v1-a              # second terminal: all six members
    python desk.py v1 v1-a sewing       # one member
"""
import asyncio, importlib, json, pathlib, sys, tempfile, time
import httpx, sentry_sdk
from claude_agent_sdk import (ClaudeAgentOptions, ClaudeSDKClient, ResultMessage, StreamEvent, UserMessage,
                              create_sdk_mcp_server, tool)
import spans
from people import PEOPLE

MODEL, AGENT = "claude-haiku-5-5", "Lending Desk"
WORK = pathlib.Path(tempfile.gettempdir()) / "lending-desk"      # an empty folder for the model process


class Turn:
    """One message from the member = one trace: invoke_agent > chat, execute_tool > http.client > the shelf's own spans."""

    def __init__(self, v, common, history, log, question, n):
        self.v, self.common, self.history, self.log, self.n = v, common, history, log, n
        history.append({"role": "user", "parts": [{"type": "text", "content": question}]})
        sentry_sdk.traces.new_trace()
        self.root = spans.span("gen_ai.invoke_agent", f"invoke_agent {AGENT}", gen_ai__operation__name="invoke_agent",
                               gen_ai__request__model=MODEL, gen_ai__input__messages=json.dumps(history[-1:]), turn=n, **common)
        self.t0 = self.ready = time.time()
        self.chat = None

    def at(self, t): return round(t - self.t0, 2)

    def event(self, e):
        k = e.get("type")
        if k == "message_start":
            self.usage, self.blocks, self.begun = dict(e["message"].get("usage") or {}), {}, self.ready
            self.chat = spans.span("gen_ai.chat", f"chat {MODEL}", self.root, start=self.begun, gen_ai__operation__name="chat", gen_ai__request__model=MODEL,
                                   gen_ai__response__model=e["message"].get("model", MODEL), gen_ai__system_instructions=self.v.SYSTEM,
                                   gen_ai__input__messages=json.dumps(self.history), **self.common)
        elif not self.chat: return
        elif k == "content_block_start": self.blocks[e["index"]] = {**e["content_block"], "raw": ""}
        elif k == "content_block_delta": self.blocks[e["index"]]["raw"] += e["delta"].get("text") or e["delta"].get("partial_json") or ""
        elif k == "message_delta": self.usage.update({a: b for a, b in (e.get("usage") or {}).items() if b is not None})
        elif k == "message_stop":
            u, parts = self.usage, []
            for b in self.blocks.values():
                if b["type"] == "text": parts.append({"type": "text", "content": b["raw"]})
                if b["type"] == "tool_use": parts.append({"type": "tool_call", "id": b["id"], "name": b["name"].split("__")[-1], "arguments": json.loads(b["raw"] or "{}")})
            cached = u.get("cache_read_input_tokens") or 0
            total = (u.get("input_tokens") or 0) + cached + (u.get("cache_creation_input_tokens") or 0)
            said = {"role": "assistant", "parts": parts}; self.history.append(said)
            for a, b in {"gen_ai.usage.input_tokens": total, "gen_ai.usage.cache_read.input_tokens": cached, "gen_ai.usage.output_tokens": u.get("output_tokens") or 0,
                         "gen_ai.usage.total_tokens": total + (u.get("output_tokens") or 0), "gen_ai.output.messages": json.dumps([said])}.items(): self.chat.set_attribute(a, b)
            self.chat.end(); self.chat = None; self.ready = time.time()
            self.log.append(dict(turn=self.n, kind="chat", start=self.at(self.begun), end=self.at(self.ready), input=total, cached=cached,
                                 output=u.get("output_tokens") or 0, parts=parts, trace=self.root.trace_id))

    def use(self, name, args, member, conversation):
        t = time.time()
        s = spans.span("gen_ai.execute_tool", f"execute_tool {name}", self.root, gen_ai__operation__name="execute_tool", gen_ai__tool__name=name,
                       gen_ai__tool__call__arguments=json.dumps(args), **self.common)
        try: out, err = json.dumps(self.v.TOOLS[name][0](dict(span=s, member=member, conversation=conversation, common=self.common), **args)), None
        except Exception as e: out, err = f"{type(e).__name__}: {e}", type(e).__name__
        if err: spans.fail(s, err, out)
        s.set_attribute("gen_ai.tool.call.result", spans.text(out)); s.end()
        self.log.append(dict(turn=self.n, kind="tool", name=name, args=args, start=self.at(t), end=self.at(time.time()), error=err, result=out, trace=self.root.trace_id))
        self.history.append({"role": "tool", "parts": [{"type": "tool_call_response", "name": name, "result": out}]})
        return out, err


async def serve(version, run, who):
    v, (member, messages, wanted) = importlib.import_module(f"tools_{version}"), PEOPLE[who]
    conversation, history, log, said = f"{run}-{who}", [], [], []
    common = {"gen_ai.agent.name": AGENT, "gen_ai.provider.name": "anthropic", "gen_ai.conversation.id": conversation, "app.version": version, "app.run": run, "member.case": who}
    common = {k.replace(".", "__"): x for k, x in common.items()}
    now = {}

    def wrap(name):
        async def handler(args):
            out, err = await asyncio.to_thread(now["turn"].use, name, args, member, conversation)
            return {"content": [{"type": "text", "text": out}], "is_error": bool(err)}
        return tool(name, *v.TOOLS[name][1:])(handler)

    WORK.mkdir(exist_ok=True)
    options = ClaudeAgentOptions(model=MODEL, system_prompt=v.SYSTEM, tools=[], mcp_servers={"desk": create_sdk_mcp_server("desk", tools=[wrap(n) for n in v.TOOLS])},
                                 strict_mcp_config=True, setting_sources=[], allowed_tools=[f"mcp__desk__{n}" for n in v.TOOLS], max_turns=12,
                                 include_partial_messages=True, cwd=str(WORK))
    async with ClaudeSDKClient(options) as client:
        for n, question in enumerate(messages, 1):
            turn = now["turn"] = Turn(v, common, history, log, question, n)
            answer = ""
            await client.query(question)
            async for m in client.receive_response():
                if isinstance(m, StreamEvent): turn.event(m.event)
                elif isinstance(m, UserMessage): turn.ready = time.time()          # tool results are in: the next model call can begin
                elif isinstance(m, ResultMessage): answer = m.result or f"[{m.subtype}]"
            turn.root.set_attribute("gen_ai.output.messages", json.dumps([{"role": "assistant", "parts": [{"type": "text", "content": answer}]}]))
            said.append(dict(question=question, answer=answer, seconds=turn.at(time.time()), trace=turn.root.trace_id))
            if n == len(messages): break
            turn.root.end()
    rows = httpx.post("http://127.0.0.1:18510/mine", json={"member": member}, headers={"X-Conversation": conversation}, timeout=30).json()["reservations"]
    ghosts = [r for r in rows if r["code"] not in answer]                          # on the shelf, but the agent never told the member
    right = sorted((r["item"], r["day"], r["quantity"]) for r in rows) == sorted(wanted)
    turn.root.set_attribute("eval.shelf_right", right); turn.root.set_attribute("eval.unreported_rows", len(ghosts)); turn.root.end()
    sentry_sdk.flush(5)
    chats = [x for x in log if x["kind"] == "chat"]
    rec = dict(who=who, version=version, run=run, shelf_right=right, unreported=len(ghosts), wanted=wanted, shelf=rows, turns=said, seconds=round(sum(x["seconds"] for x in said), 1),
               model_calls=len(chats), tool_calls=sum(x["kind"] == "tool" for x in log), input=sum(x["input"] for x in chats), output=sum(x["output"] for x in chats), log=log)
    d = spans.HERE / "runs" / run; d.mkdir(parents=True, exist_ok=True)
    (d / f"{who}.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False), "utf-8")
    print(f"{'ok ' if right and not ghosts else 'BAD'} {who:8} shelf_right={right} unreported={len(ghosts)} {rec['seconds']}s chats={len(chats)} tools={rec['tool_calls']} in={rec['input']}", flush=True)


async def main():
    version, run, only = sys.argv[1], sys.argv[2], sys.argv[3:]
    spans.setup("desk", run)
    for who in only or PEOPLE: await serve(version, run, who)

if __name__ == "__main__":
    asyncio.run(main())
