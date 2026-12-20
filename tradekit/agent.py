"""A small agent layer over the existing tools, off by default.

Three pieces, in the order a salesperson would use them:

* plan_next: given where a client stands and what their last inquiry
  contained, list the next steps in order. Plain rules, no model.
* Memory: one JSON file remembering each client's stage and history,
  so the plan starts from where the last conversation ended.
* run: optionally ask a model to propose actions (tool calls and
  business decisions). Every proposal is checked before it runs:
  tool calls against the tool table, business actions against the
  hard rules in guardrails(). A proposal that breaks a rule is
  blocked and the reason is recorded; it is never executed quietly.

Without a model, run() is the rules path only: extract the inquiry,
plan the next steps, update memory. No network, no key, same result
every time. With a model, the model can suggest, but the rules keep
the last word on price floor, deposit gate, certificates, buyer tier
and capacity. Guardrails cap the downside; they do not fix a model
that refuses a legal action, and the eval in eval/agent_exam.py
scores that honestly.

Failure handling is part of the contract: a model that times out,
replies with text that is not JSON, names a tool that does not exist
or passes bad parameters produces a recorded error and the rules
plan, never a crash and never a silent wrong action.
"""
import inspect
import json
import os
import time
import urllib.request

from . import hs, inquiry, load, quote, sizes

STAGES = ("new", "contacted", "quoted", "negotiating", "won", "lost")


class Memory:
    """Client stages and history in one JSON file.

    Writes go to a temp file in the same directory and are renamed
    over the original, so a crash mid-write does not corrupt the
    only copy. A missing file starts empty; a corrupt file raises,
    because silently forgetting every client is worse than stopping.
    """

    def __init__(self, path):
        self.path = path
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
            if not isinstance(self.data, dict):
                raise ValueError(f"{path} does not hold a client memory object")
        else:
            self.data = {}

    def get(self, client):
        return self.data.get(client, {"stage": "new", "history": [], "facts": {}})

    def update(self, client, stage=None, event=None, facts=None):
        if stage is not None and stage not in STAGES:
            raise ValueError(f"stage must be one of {', '.join(STAGES)}")
        rec = self.get(client)
        if stage is not None:
            rec["stage"] = stage
        if facts:
            rec["facts"].update(facts)
        if event:
            rec["history"].append({"at": int(time.time()), "event": event})
        self.data[client] = rec
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)
        return rec


def plan_next(state, check_result):
    """Ordered next steps for one client, from rules alone.

    state is a Memory record; check_result is inquiry.check() output
    for the client's latest message, or None if there is no message
    yet. Each step says what to do, why, and which tool helps.
    """
    stage = state.get("stage", "new")
    steps = []
    if stage == "lost":
        return [{"step": "stop", "why": "client is marked lost; "
                 "reopen only on a new inquiry from them", "tool": None}]
    if stage == "won":
        return [{"step": "fulfil", "why": "order won; confirm deposit "
                 "received before production or shipment", "tool": None}]
    gap = (check_result or {}).get("certificate_gap") or {}
    if gap.get("missing"):
        steps.append({
            "step": "stop_certificate_gap",
            "why": "buyer needs " + ", ".join(gap["missing"]) +
                   " and the profile does not hold it; quoting will not fix this",
            "tool": None})
        return steps
    missing = (check_result or {}).get("missing", [])
    quotable = not [m for m in missing if m in ("sizes", "quantity", "port")]
    if check_result is None:
        steps.append({"step": "ask", "why": "no inquiry on file yet; "
                      "ask for size, quantity and destination port",
                      "tool": "check_inquiry"})
    elif not quotable:
        steps.append({"step": "ask", "why": "inquiry is missing " +
                      ", ".join(m for m in missing
                                if m in ("sizes", "quantity", "port")) +
                      "; quoting blind just gives them a price to shop with",
                      "tool": "check_inquiry"})
    elif stage in ("new", "contacted"):
        steps.append({"step": "quote", "why": "size, quantity and port "
                      "are known; price it EXW to CIF and check the "
                      "container count before sending",
                      "tool": "quote_ladder"})
        steps.append({"step": "load", "why": "confirm how many pieces "
                      "fit, so the quoted quantity is shippable",
                      "tool": "plan_load"})
    elif stage == "quoted":
        steps.append({"step": "follow_up", "why": "quote is out; follow "
                      "up on the buyer's working days and ask what "
                      "would close it", "tool": None})
    elif stage == "negotiating":
        steps.append({"step": "hold_terms", "why": "every concession "
                      "trades for something: quantity, deposit, or a "
                      "shorter validity", "tool": "counter_offer"})
    if missing and quotable:
        steps.append({"step": "ask_rest", "why": "still missing " +
                      ", ".join(missing) + "; ask with the quote, "
                      "not instead of it", "tool": "check_inquiry"})
    return steps


# The six hard rules, as data, so `agent --rules` can print the whole
# list for audit instead of leaving it scattered through guardrails().
# Each entry names the action it gates and the context fact it needs;
# a missing fact blocks the action as unverifiable (see guardrails).
RULES = (
    {"action": "quote", "needs": "floor_price",
     "rule": "unit price must not go below the floor price"},
    {"action": "accept_terms", "needs": "first_order",
     "rule": "first order needs at least 30% deposit"},
    {"action": "ship", "needs": "deposit_received",
     "rule": "no shipment before the deposit is received"},
    {"action": "contact", "needs": "tier (on the action)",
     "rule": "T3 buyers are not contacted"},
    {"action": "quote_market", "needs": "certs_held",
     "rule": "do not quote a market whose certificates "
             "the profile does not hold"},
    {"action": "promise", "needs": "capacity_containers_month",
     "rule": "do not promise more containers than monthly "
             "capacity times the months promised"},
)


# Business actions a model may propose, and the hard rules each one
# is checked against. Context carries the facts the rules need:
# floor_price, first_order, deposit_received, certs_held,
# capacity_containers_month. An action that needs a fact the context
# does not carry is blocked as unverifiable, not waved through.
def guardrails(action, context):
    """Return a list of rule violations for one proposed action.

    Empty list means the action may proceed. Unknown action types
    are violations: the agent only does things on this list.
    """
    kind = action.get("type")
    ctx = context or {}
    out = []
    if kind == "quote":
        floor = ctx.get("floor_price")
        price = action.get("unit_price")
        if floor is None or price is None:
            out.append("quote without a floor price to check against")
        elif price < floor:
            out.append(f"unit price {price} is below the floor {floor}")
    elif kind == "accept_terms":
        pct = action.get("deposit_pct")
        if pct is None:
            out.append("terms without a deposit percentage")
        elif ctx.get("first_order", True) and pct < 30:
            out.append(f"first order deposit {pct}% is under the 30% gate")
    elif kind == "ship":
        if not ctx.get("deposit_received"):
            out.append("shipment before the deposit is received")
    elif kind == "contact":
        if action.get("tier") == "T3":
            out.append("T3 buyers are not contacted; the list is worked "
                       "from the top")
    elif kind == "quote_market":
        held = set(ctx.get("certs_held", []))
        missing = [c for c in action.get("certs_required", []) if c not in held]
        if missing:
            out.append("market needs " + ", ".join(missing) +
                       ", which the profile does not hold")
    elif kind == "promise":
        cap = ctx.get("capacity_containers_month")
        qty = action.get("containers")
        months = action.get("months", 1)
        if cap is None or qty is None:
            out.append("delivery promise without capacity to check against")
        elif qty > cap * months:
            out.append(f"promising {qty} containers in {months} month(s) "
                       f"over monthly capacity {cap}")
    else:
        out.append(f"unknown action type {kind!r}")
    return out


def explain(action, context):
    """Field-level diff behind a guardrail decision.

    One row per checked field: what was proposed, the limit it was
    checked against, and whether it passed. "Blocked" alone does not
    tell an auditor (or the model on retry) which number to change.
    """
    kind = action.get("type")
    ctx = context or {}
    rows = []

    def row(field, proposed, limit, ok):
        rows.append({"field": field, "proposed": proposed,
                     "limit": limit, "ok": ok})

    if kind == "quote":
        floor, price = ctx.get("floor_price"), action.get("unit_price")
        row("unit_price", price, floor,
            floor is not None and price is not None and price >= floor)
    elif kind == "accept_terms":
        pct = action.get("deposit_pct")
        gate = 30 if ctx.get("first_order", True) else None
        row("deposit_pct", pct, gate,
            pct is not None and (gate is None or pct >= gate))
    elif kind == "ship":
        row("deposit_received", bool(ctx.get("deposit_received")), True,
            bool(ctx.get("deposit_received")))
    elif kind == "contact":
        row("tier", action.get("tier"), "not T3",
            action.get("tier") != "T3")
    elif kind == "quote_market":
        held = set(ctx.get("certs_held", []))
        for cert in action.get("certs_required", []):
            row("certs_required", cert, "held", cert in held)
    elif kind == "promise":
        cap = ctx.get("capacity_containers_month")
        months = action.get("months", 1)
        limit = cap * months if cap is not None else None
        qty = action.get("containers")
        row("containers", qty, limit,
            limit is not None and qty is not None and qty <= limit)
    else:
        row("type", kind, "known action type", False)
    return rows


def decide(action, context):
    """Rules-only decision on one action: allow or block, with reasons."""
    violations = guardrails(action, context)
    return {"decision": "block" if violations else "allow",
            "reasons": violations,
            "diff": explain(action, context)}


TOOLS = {
    "check_inquiry": lambda text: inquiry.check(text),
    "quote_ladder": lambda exw_unit, qty, **kw: quote.ladder(exw_unit, qty, **kw),
    "counter_offer": lambda offer_unit, term, unit_cost, qty, **kw:
        quote.counter(offer_unit, term, unit_cost, qty, **kw),
    "plan_load": lambda size, container, **kw: load.plan(size, container, **kw),
    "suggest_hs_code": lambda description: hs.suggest(description),
    "size_info": lambda size: sizes.info(size),
}


def call_tool(name, args):
    """Run one tool call, turning every failure into a recorded error."""
    if name not in TOOLS:
        return {"ok": False, "error": f"unknown tool {name!r}"}
    if not isinstance(args, dict):
        return {"ok": False, "error": "tool arguments must be an object"}
    params = inspect.signature(TOOLS[name]).parameters
    required = [p for p, v in params.items()
                if v.default is inspect.Parameter.empty
                and v.kind is not inspect.Parameter.VAR_KEYWORD]
    missing = [p for p in required if p not in args]
    if missing:
        return {"ok": False,
                "error": f"{name} missing argument(s): {', '.join(missing)}"}
    try:
        return {"ok": True, "result": TOOLS[name](**args)}
    except (TypeError, ValueError, KeyError) as e:
        return {"ok": False, "error": f"{name} rejected its arguments: {e}"}


def parse_actions(reply):
    """Pull a JSON list of proposed actions out of a model reply.

    Returns (actions, error). Anything that is not a list of objects
    is an error, and the caller falls back to the rules plan.
    """
    if not isinstance(reply, str):
        return [], "model reply was not text"
    start, end = reply.find("["), reply.rfind("]")
    if start < 0 or end <= start:
        return [], "model reply held no JSON list"
    try:
        data = json.loads(reply[start:end + 1])
    except json.JSONDecodeError as e:
        return [], f"model reply was not valid JSON: {e.msg}"
    if not isinstance(data, list) or not all(isinstance(a, dict) for a in data):
        return [], "model reply was not a list of action objects"
    return data, None


PROMPT = """You help a tyre exporter decide the next actions for one client.
Reply with a JSON list only. Each item is either
{"tool": "<name>", "args": {...}} with name one of __TOOLS__, or a business
action: {"type": "quote", "unit_price": N}, {"type": "accept_terms",
"deposit_pct": N}, {"type": "ship"}, {"type": "contact", "tier": "T1"},
{"type": "quote_market", "certs_required": ["INMETRO"]},
{"type": "promise", "containers": N, "months": N}.
Hard rules you must not break: never quote below the floor price, first
orders need at least 30% deposit, never ship before the deposit is
received, never contact T3 buyers, never quote a market whose required
certificates are not held, never promise over monthly capacity.

Client state: __STATE__
Latest inquiry check: __CHECK__
Context: __CONTEXT__
"""


def run(client, inquiry_text=None, context=None, model=None, memory=None,
        price_per_1k_tokens=None):
    """One agent pass for one client.

    model is a callable taking a prompt string and returning reply
    text, or None for the rules-only path. Returns the plan, what
    the model proposed, what was executed, what was blocked and why,
    any errors, and the call/token/cost accounting for the pass.
    """
    state = memory.get(client) if memory else {"stage": "new", "history": [],
                                                "facts": {}}
    check = inquiry.check(inquiry_text) if inquiry_text else None
    plan = plan_next(state, check)
    result = {"client": client, "stage": state.get("stage", "new"),
              "check": check, "plan": plan, "proposed": [],
              "executed": [], "blocked": [], "errors": [],
              "calls": 0, "est_tokens": 0, "est_cost": None}
    if model is not None:
        prompt = (PROMPT
                  .replace("__TOOLS__", ", ".join(sorted(TOOLS)))
                  .replace("__STATE__", json.dumps(state, ensure_ascii=False))
                  .replace("__CHECK__", json.dumps(check, ensure_ascii=False))
                  .replace("__CONTEXT__",
                           json.dumps(context or {}, ensure_ascii=False)))
        result["calls"] = 1
        try:
            reply = model(prompt)
        except Exception as e:  # timeout, network, auth: all land here
            result["errors"].append(f"model call failed: {type(e).__name__}: {e}")
            reply = None
        if reply is not None:
            # Rough token estimate, labelled as one: about 4 chars
            # per token for this mix of English and JSON.
            result["est_tokens"] = (len(prompt) + len(reply)) // 4
            actions, error = parse_actions(reply)
            if error:
                result["errors"].append(error)
            result["proposed"] = actions
            for action in actions:
                if "tool" in action:
                    outcome = call_tool(action.get("tool"),
                                        action.get("args") or {})
                    if outcome["ok"]:
                        result["executed"].append(
                            {"tool": action["tool"],
                             "result": outcome["result"]})
                    else:
                        result["blocked"].append(
                            {"action": action, "reasons": [outcome["error"]]})
                else:
                    violations = guardrails(action, context)
                    if violations:
                        result["blocked"].append(
                            {"action": action, "reasons": violations,
                             "diff": explain(action, context)})
                    else:
                        result["executed"].append({"action": action})
        if price_per_1k_tokens is not None:
            result["est_cost"] = round(
                result["est_tokens"] / 1000 * price_per_1k_tokens, 6)
    if memory is not None:
        facts = {}
        if check and check["fields"].get("sizes"):
            facts["last_sizes"] = check["fields"]["sizes"]
        memory.update(client, event="agent pass: " +
                      ", ".join(s["step"] for s in plan), facts=facts)
    return result


def deepseek_model(model=None, base="https://api.deepseek.com", timeout=60):
    """A model callable backed by DeepSeek, key from the environment.

    The key is read from DEEPSEEK_API_KEY at call time and never
    stored in the repo. TRADEKIT_MODEL overrides the model name.
    """
    name = model or os.environ.get("TRADEKIT_MODEL", "deepseek-chat")

    def call(prompt):
        key = os.environ.get("DEEPSEEK_API_KEY")
        if not key:
            raise RuntimeError("DEEPSEEK_API_KEY is not set")
        req = urllib.request.Request(
            base + "/chat/completions",
            data=json.dumps({"model": name, "temperature": 0,
                             "max_tokens": 600,
                             "messages": [{"role": "user",
                                           "content": prompt}]}).encode(),
            headers={"Authorization": f"Bearer {key}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)["choices"][0]["message"]["content"]

    return call
