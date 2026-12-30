import io
import json
import unittest

import tradekit
from tradekit import mcp


def rpc(method, params=None, msg_id=1):
    msg = {"jsonrpc": "2.0", "id": msg_id, "method": method}
    if params is not None:
        msg["params"] = params
    return mcp.handle(msg)


class TestMcp(unittest.TestCase):
    def test_initialize_echoes_supported_protocol(self):
        r = rpc("initialize", {"protocolVersion": "2025-03-26"})
        self.assertEqual(r["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(r["result"]["serverInfo"]["name"], "tradekit")

    def test_server_info_version_matches_package(self):
        r = rpc("initialize", {"protocolVersion": "2025-03-26"})
        self.assertEqual(r["result"]["serverInfo"]["version"],
                         tradekit.__version__)

    def test_initialize_unknown_protocol_falls_back(self):
        r = rpc("initialize", {"protocolVersion": "1999-01-01"})
        self.assertEqual(r["result"]["protocolVersion"],
                         mcp.DEFAULT_PROTOCOL)

    def test_notification_gets_no_reply(self):
        self.assertIsNone(mcp.handle(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_tools_list_has_schemas(self):
        tools = rpc("tools/list")["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertEqual(names, {"check_inquiry", "suggest_hs_code",
                                 "quote_ladder", "plan_load",
                                 "match_buyers", "dedupe_buyers",
                                 "size_info"})
        for t in tools:
            self.assertEqual(t["inputSchema"]["type"], "object")
            self.assertTrue(t["inputSchema"]["required"])

    def test_call_hs(self):
        r = rpc("tools/call", {"name": "suggest_hs_code", "arguments": {
            "description": "new truck tyre 315/80R22.5"}})
        self.assertFalse(r["result"]["isError"])
        codes = [s["code"] for s in
                 r["result"]["structuredContent"]["suggestions"]]
        self.assertIn("401120", codes)

    def test_call_quote_matches_cli_math(self):
        r = rpc("tools/call", {"name": "quote_ladder", "arguments": {
            "exw_unit": 118, "qty": 240, "inland_total": 350,
            "port_total": 420, "freight_total": 4200,
            "insurance_rate": 0.003}})
        self.assertEqual(r["result"]["structuredContent"]["CIF"], 139.17)

    def test_call_unknown_tool_is_tool_error(self):
        r = rpc("tools/call", {"name": "nope", "arguments": {}})
        self.assertTrue(r["result"]["isError"])
        self.assertIn("unknown tool", r["result"]["content"][0]["text"])

    def test_call_missing_argument_is_tool_error(self):
        r = rpc("tools/call", {"name": "check_inquiry", "arguments": {}})
        self.assertTrue(r["result"]["isError"])
        self.assertIn("missing argument", r["result"]["content"][0]["text"])

    def test_tools_declare_read_only(self):
        for t in rpc("tools/list")["result"]["tools"]:
            self.assertTrue(t["annotations"]["readOnlyHint"])
            self.assertFalse(t["annotations"]["destructiveHint"])
            self.assertFalse(t["inputSchema"]["additionalProperties"])

    def test_wrong_type_is_tool_error(self):
        r = rpc("tools/call", {"name": "check_inquiry",
                               "arguments": {"text": 42}})
        self.assertTrue(r["result"]["isError"])
        self.assertIn("must be a string", r["result"]["content"][0]["text"])

    def test_unknown_argument_is_tool_error(self):
        r = rpc("tools/call", {"name": "size_info", "arguments": {
            "size": "12R22.5", "path": "/etc/passwd"}})
        self.assertTrue(r["result"]["isError"])
        self.assertIn("unknown argument", r["result"]["content"][0]["text"])

    def test_oversized_text_is_tool_error(self):
        r = rpc("tools/call", {"name": "check_inquiry",
                               "arguments": {"text": "x" * 20001}})
        self.assertTrue(r["result"]["isError"])
        self.assertIn("too long", r["result"]["content"][0]["text"])

    def test_bool_and_fractional_qty_rejected(self):
        for qty in (True, 2.5, 0):
            r = rpc("tools/call", {"name": "quote_ladder", "arguments": {
                "exw_unit": 118, "qty": qty}})
            self.assertTrue(r["result"]["isError"], qty)

    def test_unknown_method_is_protocol_error(self):
        r = rpc("resources/list")
        self.assertEqual(r["error"]["code"], -32601)

    def test_self_check_covers_every_tool(self):
        steps = mcp.self_check()
        self.assertTrue(all(ok for _, ok, _ in steps), steps)
        self.assertEqual([n for n, _, _ in steps],
                         ["initialize", "tools/list"] +
                         [t["name"] for t in mcp.TOOLS])

    def test_serve_round_trip_and_parse_error(self):
        inp = io.StringIO(
            '{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
            "not json\n"
            '{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        out = io.StringIO()
        mcp.serve(inp, out)
        lines = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["result"], {})
        self.assertEqual(lines[1]["error"]["code"], -32700)

    def test_oversized_nested_arguments_rejected_with_limit(self):
        # Field caps alone cannot bound a nested object: a profile
        # carrying megabytes, or nesting past the depth cap, must be
        # a plain tool error naming the limit -- not a hang, not a
        # silent truncation.
        r = rpc("tools/call", {"name": "match_buyers", "arguments": {
            "profile": {"notes": "x" * (mcp.MAX_ARGUMENT_CHARS + 1)},
            "buyers": []}})
        self.assertTrue(r["result"]["isError"])
        self.assertIn("too large", r["result"]["content"][0]["text"])
        self.assertIn(str(mcp.MAX_ARGUMENT_CHARS),
                      r["result"]["content"][0]["text"])
        deep, cur = {}, None
        cur = deep
        for _ in range(mcp.MAX_ARGUMENT_DEPTH + 5):
            cur["a"] = {}
            cur = cur["a"]
        with self.assertRaises(ValueError) as cm:
            mcp.call_tool("match_buyers",
                          {"profile": deep, "buyers": []})
        self.assertIn("too deep", str(cm.exception))


if __name__ == "__main__":
    unittest.main()


class TestMcpDedupe(unittest.TestCase):
    def test_dedupe_merges_and_reports_source_indices(self):
        r = rpc("tools/call", {"name": "dedupe_buyers", "arguments": {
            "buyers": [
                {"name": "Example Buyer Ltd", "country": "Nigeria",
                 "contacts": []},
                {"name": "EXAMPLE BUYER", "country": "Nigeria",
                 "contacts": []},
                {"name": "Other Motors", "country": "Kenya",
                 "contacts": []}]}})
        self.assertFalse(r["result"]["isError"])
        data = r["result"]["structuredContent"]
        self.assertEqual(data["buyers_before"], 3)
        self.assertEqual(data["buyers_after"], 2)
        self.assertEqual(len(data["merges"]), 1)
        self.assertEqual(data["merges"][0]["source_indices"], [0, 1])

    def test_dedupe_threshold_out_of_range_is_an_error(self):
        r = rpc("tools/call", {"name": "dedupe_buyers", "arguments": {
            "buyers": [], "threshold": 1.5}})
        self.assertTrue(r["result"]["isError"])
