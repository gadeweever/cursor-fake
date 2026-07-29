#!/usr/bin/env python3
"""Tiny MCP (Model Context Protocol) client for the Foxglove desktop bridge.

The desktop MCP bridge speaks JSON-RPC 2.0 over the "streamable HTTP" transport
at http://127.0.0.1:7333/mcp and requires a bearer token (shown in
Settings -> MCP, or via ``desktopBridge.getMcpBridgeState()``).

Usage:
    python3 mcp_client.py <bearer-token> [tool_name] [json_args]

With no tool name it runs ``initialize`` + ``tools/list``. With a tool name it
additionally calls that tool. Examples:

    python3 mcp_client.py $TOKEN
    python3 mcp_client.py $TOKEN session__status__v1
    python3 mcp_client.py $TOKEN data_source__list_topics__v1
"""

import json
import sys
import urllib.error
import urllib.request

URL = "http://127.0.0.1:7333/mcp"


def _parse_body(raw, content_type):
    """Handle both plain JSON and text/event-stream (SSE) responses."""
    text = raw.decode("utf-8", "replace")
    is_sse = "text/event-stream" in (content_type or "") or text.lstrip().startswith(("event:", "data:"))
    if is_sse:
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                payload = line[5:].strip()
                if payload:
                    try:
                        return json.loads(payload)
                    except json.JSONDecodeError:
                        pass
        return {"_raw": text}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"_raw": text}


def rpc(method, params, token, session_id=None, notification=False):
    body = {"jsonrpc": "2.0", "method": method}
    if not notification:
        body["id"] = 1
    if params is not None:
        body["params"] = params
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session_id:
        headers["mcp-session-id"] = session_id
    request = urllib.request.Request(URL, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return (
                response.status,
                response.headers.get("mcp-session-id"),
                _parse_body(response.read(), response.headers.get("content-type")),
            )
    except urllib.error.HTTPError as error:
        return error.code, None, _parse_body(error.read(), error.headers.get("content-type"))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    token = sys.argv[1]
    tool = sys.argv[2] if len(sys.argv) > 2 else None
    tool_args = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}

    status, session_id, resp = rpc(
        "initialize",
        {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "foxglove-mcp-client", "version": "1.0.0"},
        },
        token,
    )
    print("== initialize ==", "HTTP", status)
    print(json.dumps(resp.get("result", resp), indent=2))
    if session_id:
        rpc("notifications/initialized", {}, token, session_id=session_id, notification=True)

    status, _, resp = rpc("tools/list", {}, token, session_id=session_id)
    tools = (resp.get("result") or {}).get("tools", [])
    print(f"\n== tools/list == HTTP {status} -> {len(tools)} tools")
    for entry in tools:
        desc = (entry.get("description") or "").splitlines()[0][:90]
        print(f"  - {entry.get('name')}: {desc}")

    if tool:
        status, _, resp = rpc("tools/call", {"name": tool, "arguments": tool_args}, token, session_id=session_id)
        print(f"\n== tools/call {tool} == HTTP {status}")
        print(json.dumps(resp.get("result", resp), indent=2))


if __name__ == "__main__":
    main()
