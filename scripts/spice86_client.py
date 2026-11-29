"""Minimal client for the Spice86 MCP server, for scripts that watch a running program.

Usage: spice86_client.py list | spice86_client.py TOOL [JSON arguments]
"""
import json, sys, time, urllib.request

URL = "http://localhost:8081/mcp"


def rpc(method, params, timeout=30):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    request = urllib.request.Request(URL, json.dumps(body).encode(), {
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    text = urllib.request.urlopen(request, timeout=timeout).read().decode()
    data = [line[5:] for line in text.splitlines() if line.startswith("data:")]
    return json.loads(data[-1] if data else text)


def call(name, arguments=None):
    result = rpc("tools/call", {"name": name, "arguments": arguments or {}})["result"]
    return result.get("structuredContent") or json.loads(result["content"][0]["text"])


def words(segment, offset, count):
    data = call("read_memory", {"segment": segment, "offset": offset, "length": count * 2})["Data"]
    raw = bytes.fromhex(data)
    return [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]


def set_breakpoints(segment, offsets):
    """Replace all breakpoints with execution breakpoints at segment:offsets."""
    call("clear_breakpoints")
    for offset in offsets:
        call("add_breakpoint", {"address": segment * 16 + offset,
                                "type": "CPU_EXECUTION_ADDRESS", "condition": None})


def stopped_at(segment, offsets):
    """Return the CPU state if the emulator is stopped at one of the offsets, else None."""
    first = call("read_cpu_state")
    if first["CS"] != segment or first["IP"] not in offsets:
        return None
    time.sleep(0.05)
    second = call("read_cpu_state")
    return second if second["Cycles"] == first["Cycles"] else None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if sys.argv[1] == "list":
        for tool in rpc("tools/list", {})["result"]["tools"]:
            print(tool["name"])
    else:
        print(json.dumps(call(sys.argv[1], json.loads(sys.argv[2]) if len(sys.argv) > 2 else None))[:6000])
