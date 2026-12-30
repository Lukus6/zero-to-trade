"""MCP server over stdio: python -m tradekit mcp

Speaks the Model Context Protocol (JSON-RPC 2.0, one message per line)
so an AI agent can call the same functions the CLI exposes: inquiry
check, HS suggestion, quote ladder, container load, buyer matching and
tyre size lookup. Standard library only, no network, no file access:
buyer matching takes the profile and buyer list inline as JSON values,
not paths, so the agent cannot read arbitrary files through this server.

Implemented methods: initialize, ping, tools/list, tools/call.
Notifications (messages without an id) get no reply, per JSON-RPC.

Every tool is a pure function of its arguments: no writes, no network,
no files. They say so in their annotations (readOnlyHint and friends),
and arguments are checked against the advertised schema before a tool
runs, so a client that sends the wrong type or a megabyte of text gets
a plain error instead of a traceback or a long hang.
"""
import json
import math
import sys

from . import __version__, buyers, dedup, hs, inquiry, load, quote, sizes

# 2026-07-28 dropped the initialize handshake; supporting it
# needs a second transport path, not just a version string.
SUPPORTED_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18",
                       "2025-11-25")
DEFAULT_PROTOCOL = "2025-06-18"

# Per-field caps are in the schemas; these two bound the whole call, so
# a nested object (profile, buyer rows) cannot smuggle in an unbounded
# payload or nesting depth past the field checks. Over the cap is a
# plain error naming the limit, never a silent truncation.
MAX_ARGUMENT_CHARS = 4_000_000
MAX_ARGUMENT_DEPTH = 32


def _tool(name, description, properties, required):
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    }


def _str(max_len):
    return {"type": "string", "maxLength": max_len}


_NUM = {"type": "number", "minimum": 0}
_TEXT = _str(20000)

TOOLS = [
    _tool("check_inquiry",
          "Score a buyer's inquiry text: sizes, quantity, port, incoterm, "
          "payment, lead time and certificates found, what is missing, and "
          "questions to ask.",
          {"text": _TEXT}, ["text"]),
    _tool("suggest_hs_code",
          "Suggest 6-digit HS codes (4011-4013) for a tyre or tube from a "
          "plain description. Suggestion only, not a customs ruling.",
          {"description": _str(2000)}, ["description"]),
    _tool("quote_ladder",
          "EXW to FOB/CFR/CIF unit prices. Shipment costs are totals for "
          "the whole shipment and are spread over qty. insurance_rate is "
          "a fraction, e.g. 0.003.",
          {"exw_unit": _NUM,
           "qty": {"type": "integer", "minimum": 1, "maximum": 1000000},
           "inland_total": _NUM, "port_total": _NUM,
           "freight_total": _NUM,
           "insurance_rate": {"type": "number", "minimum": 0,
                              "maximum": 0.1}},
          ["exw_unit", "qty"]),
    _tool("plan_load",
          "How many tyres of a size fit in a container (20GP, 40GP, "
          "40HQ), with a weight check when unit_kg is given. Geometry "
          "only unless history (past loads) is supplied.",
          {"size": _str(64), "container": _str(16), "unit_kg": _NUM,
           "history": {"type": "array", "maxItems": 1000,
                       "items": {"type": "object"}}},
          ["size", "container"]),
    _tool("match_buyers",
          "Rank buyers for a seller profile. profile and buyers are the "
          "same JSON structures the CLI reads from files. Certificates "
          "are a hard gate; contacts without a source are dropped.",
          {"profile": {"type": "object"},
           "buyers": {"type": "array", "maxItems": 5000,
                      "items": {"type": "object"}},
           "mode": {"type": "string", "enum": ["rules", "bm25", "hybrid"]},
           "top": {"type": "integer", "minimum": 1, "maximum": 500}},
          ["profile", "buyers"]),
    _tool("dedupe_buyers",
          "Merge duplicate buyer records (same company under different "
          "spellings) before ranking or outreach. buyers is the same "
          "JSON list the CLI reads from a file. Returns the merged "
          "list plus one report entry per merge, with the source row "
          "indices so a merge can be undone by hand. Read-only: "
          "nothing is written anywhere.",
          {"buyers": {"type": "array", "maxItems": 5000,
                      "items": {"type": "object"}},
           "threshold": {"type": "number", "minimum": 0.5,
                         "maximum": 1.0}},
          ["buyers"]),
    _tool("size_info",
          "Dimensions of a tyre size and the nearest sizes by width and "
          "overall diameter on the same rim. Nearest by dimensions only, "
          "not a fitment recommendation.",
          {"size": _str(64)}, ["size"]),
]


def _check_value(field, value, schema):
    kind = schema["type"]
    if kind == "string":
        if not isinstance(value, str):
            raise ValueError(f"{field} must be a string")
        if len(value) > schema.get("maxLength", 1 << 30):
            raise ValueError(
                f"{field} is too long (max {schema['maxLength']} chars)")
        if "enum" in schema and value not in schema["enum"]:
            raise ValueError(
                f"{field} must be one of {', '.join(schema['enum'])}")
    elif kind in ("number", "integer"):
        # bool is an int subclass; True is not a quantity.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{field} must be a number")
        if kind == "integer" and not float(value).is_integer():
            raise ValueError(f"{field} must be a whole number")
        if not math.isfinite(value):
            raise ValueError(f"{field} must be finite")
        if "minimum" in schema and value < schema["minimum"]:
            raise ValueError(f"{field} must be at least {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            raise ValueError(f"{field} must be at most {schema['maximum']}")
    elif kind == "array":
        if not isinstance(value, list):
            raise ValueError(f"{field} must be an array")
        if len(value) > schema.get("maxItems", 1 << 30):
            raise ValueError(
                f"{field} has too many items (max {schema['maxItems']})")
        item = schema.get("items", {})
        if item.get("type") == "object" and not all(
                isinstance(x, dict) for x in value):
            raise ValueError(f"every item of {field} must be an object")
    elif kind == "object":
        if not isinstance(value, dict):
            raise ValueError(f"{field} must be an object")


def validate(name, args):
    """Check arguments against the tool's advertised schema. Raises
    ValueError with a message the calling agent can act on."""
    tool = next((t for t in TOOLS if t["name"] == name), None)
    if tool is None:
        raise ValueError(f"unknown tool: {name}")
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    schema = tool["inputSchema"]
    for field in args:
        if field not in schema["properties"]:
            raise ValueError(f"unknown argument: {field}")
    for field in schema["required"]:
        if field not in args:
            raise KeyError(field)
    for field, value in args.items():
        _check_value(field, value, schema["properties"][field])
    _check_size(args)


def _check_size(args):
    stack = [(args, 0)]
    while stack:
        value, depth = stack.pop()
        if depth > MAX_ARGUMENT_DEPTH:
            raise ValueError(
                f"arguments nested too deep (max {MAX_ARGUMENT_DEPTH} "
                "levels)")
        if isinstance(value, dict):
            stack.extend((v, depth + 1) for v in value.values())
        elif isinstance(value, list):
            stack.extend((v, depth + 1) for v in value)
    size = len(json.dumps(args, ensure_ascii=False))
    if size > MAX_ARGUMENT_CHARS:
        raise ValueError(
            f"arguments too large ({size} chars, max "
            f"{MAX_ARGUMENT_CHARS}); split the list and call again")


def call_tool(name, args):
    """Run one tool and return its result as plain data."""
    validate(name, args)
    if name == "check_inquiry":
        return inquiry.check(args["text"])
    if name == "suggest_hs_code":
        return {"suggestions": hs.suggest(args["description"])}
    if name == "quote_ladder":
        return quote.ladder(
            args["exw_unit"], args["qty"],
            inland_total=args.get("inland_total", 0.0),
            port_total=args.get("port_total", 0.0),
            freight_total=args.get("freight_total", 0.0),
            insurance_rate=args.get("insurance_rate", 0.0))
    if name == "plan_load":
        return load.plan(args["size"], args["container"],
                         unit_kg=args.get("unit_kg"),
                         history=args.get("history"))
    if name == "match_buyers":
        rows = buyers.rank(args["profile"], args["buyers"],
                           mode=args.get("mode", "rules"),
                           top=args.get("top", 10))
        return {"matches": rows,
                "filtered_out": [{"name": n, "reason": why}
                                  for n, why in buyers.excluded(
                                      args["profile"], args["buyers"])]}
    if name == "dedupe_buyers":
        merged, report = dedup.dedupe(
            args["buyers"], threshold=args.get("threshold", 0.88))
        return {"buyers_before": len(args["buyers"]),
                "buyers_after": len(merged),
                "merged": merged, "merges": report}
    if name == "size_info":
        return sizes.info(args["size"])
    raise ValueError(f"unknown tool: {name}")


def _result(msg_id, result):
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id, code, message):
    return {"jsonrpc": "2.0", "id": msg_id,
            "error": {"code": code, "message": message}}


def handle(msg):
    """One JSON-RPC message in, one response dict out (None for
    notifications, which must not be answered)."""
    if not isinstance(msg, dict):
        return _error(None, -32600, "invalid request")
    method = msg.get("method")
    msg_id = msg.get("id")
    if msg_id is None:
        return None
    params = msg.get("params") or {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        version = asked if asked in SUPPORTED_PROTOCOLS else DEFAULT_PROTOCOL
        return _result(msg_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "tradekit", "version": __version__},
        })
    if method == "ping":
        return _result(msg_id, {})
    if method == "tools/list":
        return _result(msg_id, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        try:
            data = call_tool(name, params.get("arguments") or {})
        except KeyError as e:
            data, is_error = f"missing argument: {e.args[0]}", True
        except (ValueError, TypeError) as e:
            data, is_error = str(e), True
        else:
            is_error = False
        text = data if is_error else json.dumps(data, ensure_ascii=False)
        result = {"content": [{"type": "text", "text": text}],
                  "isError": is_error}
        if not is_error:
            result["structuredContent"] = data
        return _result(msg_id, result)
    return _error(msg_id, -32601, f"method not found: {method}")


_SELF_CHECK_ARGS = {
    "check_inquiry": {"text": "quote 12R22.5 1x40HQ CIF Lagos TT"},
    "suggest_hs_code": {"description": "new truck tyre 315/80R22.5"},
    "quote_ladder": {"exw_unit": 118, "qty": 240, "freight_total": 4200},
    "plan_load": {"size": "315/80R22.5", "container": "40HQ"},
    "match_buyers": {
        "profile": {"categories": ["TBR"], "sizes": ["12R22.5"],
                    "certs": [], "markets": ["Nigeria"]},
        "buyers": [{"name": "Example Buyer", "country": "Nigeria",
                    "categories": ["TBR"], "sizes": ["12R22.5"],
                    "certs_required": [], "description": "truck tyres",
                    "contacts": []}]},
    "dedupe_buyers": {"buyers": [
        {"name": "Example Buyer Ltd", "country": "Nigeria",
         "contacts": []},
        {"name": "EXAMPLE BUYER", "country": "Nigeria",
         "contacts": []}]},
    "size_info": {"size": "12R22.5"},
}


def self_check():
    """Run initialize, tools/list and one call per tool through handle().

    Returns [(step, ok, detail)]. This is what a user runs when their
    MCP client cannot connect: it separates "server is broken" from
    "client config is wrong" without needing a client at all.
    """
    steps = []
    r = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": DEFAULT_PROTOCOL}})
    ok = bool(r and r.get("result", {}).get("serverInfo"))
    steps.append(("initialize", ok,
                  r["result"]["protocolVersion"] if ok else str(r)))
    r = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [t["name"] for t in r["result"]["tools"]] if r else []
    steps.append(("tools/list", names == [t["name"] for t in TOOLS],
                  ", ".join(names)))
    for name in names:
        r = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                    "params": {"name": name,
                               "arguments": _SELF_CHECK_ARGS[name]}})
        result = (r or {}).get("result", {})
        ok = not result.get("isError", True)
        detail = "" if ok else result.get("content", [{}])[0].get("text", "")
        steps.append((name, ok, detail))
    return steps


def serve(stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            resp = _error(None, -32700, "parse error")
        else:
            resp = handle(msg)
        if resp is not None:
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()
