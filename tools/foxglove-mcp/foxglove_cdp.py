#!/usr/bin/env python3
"""Minimal Chrome DevTools Protocol (CDP) client for driving the Foxglove desktop app.

Foxglove desktop is an Electron app. When it is launched with
``--remote-debugging-port=<port>`` it exposes a CDP endpoint that lets us:

* evaluate JavaScript in the renderer,
* register scripts that run before the app's own code (``addScriptToEvaluateOnNewDocument``),
* dispatch synthetic drag/drop events (used to open a local file),
* capture screenshots.

The only third-party dependency is ``websocket-client`` (``pip install websocket-client``).
"""

import base64
import json
import time
import urllib.request

import websocket  # from the "websocket-client" package

CDP_HTTP = "http://127.0.0.1:9222"


def get_targets(cdp_http=CDP_HTTP):
    with urllib.request.urlopen(cdp_http + "/json") as response:
        return json.load(response)


def find_page(match_url=None, match_title=None, index=None, cdp_http=CDP_HTTP):
    pages = [t for t in get_targets(cdp_http) if t.get("type") == "page"]
    if index is not None:
        return pages[index]
    for target in pages:
        if match_url and match_url in target.get("url", ""):
            return target
        if match_title and match_title in target.get("title", ""):
            return target
    return pages[0] if pages else None


class CDP:
    """A very small synchronous CDP session over a single page websocket."""

    def __init__(self, ws_url):
        # suppress_origin is required: Chromium rejects DevTools websocket
        # handshakes that carry an Origin header unless launched with
        # --remote-allow-origins.
        self.ws = websocket.create_connection(
            ws_url, max_size=None, timeout=60, suppress_origin=True
        )
        self._id = 0

    def send(self, method, params=None, timeout=30):
        self._id += 1
        message_id = self._id
        self.ws.send(json.dumps({"id": message_id, "method": method, "params": params or {}}))
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.ws.settimeout(max(0.1, deadline - time.time()))
            try:
                message = json.loads(self.ws.recv())
            except Exception:
                continue
            if message.get("id") == message_id:
                if "error" in message:
                    raise RuntimeError(f"{method} error: {message['error']}")
                return message.get("result")
        raise TimeoutError(f"Timeout waiting for {method}")

    def eval(self, expression, await_promise=False, timeout=30):
        result = self.send(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": await_promise,
            },
            timeout=timeout,
        )
        if "exceptionDetails" in result:
            raise RuntimeError("JS exception: " + json.dumps(result["exceptionDetails"]))
        return result.get("result", {}).get("value")

    def add_preload_script(self, source):
        """Register JS that runs before any of the page's own scripts, on every load."""
        return self.send("Page.addScriptToEvaluateOnNewDocument", {"source": source})

    def reload(self):
        self.send("Page.reload")

    def drop_files(self, files, x=10, y=10):
        """Open local files by simulating Foxglove's own drag-drop injection.

        Foxglove's main process opens files this exact way (mimeType
        ``application/foxglove-inject-files`` + dragEnter then drop at 10,10).
        """
        data = {
            "items": [{"mimeType": "application/foxglove-inject-files", "data": "some-data"}],
            "files": list(files),
            "dragOperationsMask": 1,
        }
        self.send("Input.dispatchDragEvent", {"type": "dragEnter", "x": x, "y": y, "data": data})
        self.send("Input.dispatchDragEvent", {"type": "drop", "x": x, "y": y, "data": data})

    def screenshot(self, path):
        result = self.send("Page.captureScreenshot", {"format": "png"})
        with open(path, "wb") as handle:
            handle.write(base64.b64decode(result["data"]))
        return path

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def connect(match_url="app.html", match_title=None, index=None, cdp_http=CDP_HTTP):
    target = find_page(match_url=match_url, match_title=match_title, index=index, cdp_http=cdp_http)
    if not target:
        raise RuntimeError("No CDP page target found. Is Foxglove running with --remote-debugging-port?")
    session = CDP(target["webSocketDebuggerUrl"])
    session.send("Page.enable")
    session.send("Runtime.enable")
    session.send("DOM.enable")
    return session
