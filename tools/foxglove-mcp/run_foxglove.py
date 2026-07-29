#!/usr/bin/env python3
"""Drive the Foxglove desktop app: load a local .mcap and enable the MCP server.

Prerequisites:
  * Foxglove desktop installed (see README).
  * A running X display (the VM desktop, e.g. DISPLAY=:1).
  * Foxglove launched with a remote debugging port, e.g.:

      DISPLAY=:1 /opt/Foxglove/foxglove-studio \
        --remote-debugging-port=9222 --no-sandbox --disable-gpu-sandbox \
        --disable-dev-shm-usage --use-gl=angle --use-angle=swiftshader \
        --enable-unsafe-swiftshader --ignore-gpu-blocklist &

    (SwiftShader flags give software WebGL so 3D panels render without a GPU.)

Then run:

    python3 run_foxglove.py --file /workspace/drone-data.mcap

This will: inject the offline bootstrap, navigate to /view, drop the file,
enable the MCP bridge, and print the MCP url + bearer token.
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from auth_bootstrap import get_bootstrap_script  # noqa: E402
from foxglove_cdp import connect  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--file", required=True, help="Absolute path to the .mcap file to load")
    parser.add_argument("--screenshot", default=None, help="Optional path to save a screenshot of the loaded view")
    parser.add_argument("--org-slug", default="local", help="Local org slug used in the in-app route")
    args = parser.parse_args()

    mcap_path = os.path.abspath(args.file)
    if not os.path.isfile(mcap_path):
        sys.exit(f"File not found: {mcap_path}")

    cdp = connect(match_url="app.html")

    print("Injecting offline bootstrap + MCP feature flag ...")
    cdp.add_preload_script(get_bootstrap_script())
    cdp.eval(f"window.location.hash = '#/{args.org_slug}/view'")
    cdp.reload()

    # Wait for the workspace to render.
    for _ in range(20):
        time.sleep(1)
        if "/view" in (cdp.eval("window.location.href") or ""):
            body = cdp.eval("document.body.innerText") or ""
            if "No data source" in body or "Topics" in body:
                break

    print(f"Dropping local file: {mcap_path}")
    cdp.drop_files([mcap_path])
    for _ in range(25):
        time.sleep(1)
        if "drone-data" in (cdp.eval("document.body.innerText") or "") or "mcap-local-file" in (
            cdp.eval("window.location.href") or ""
        ):
            break

    loaded = "mcap-local-file" in (cdp.eval("window.location.href") or "")
    print(f"Data source loaded: {loaded}")

    print("Enabling the MCP bridge (setting + feature flag) ...")
    cdp.eval("(() => { window.desktopBridge.setMcpBridgeEnabled(true, true); return true; })()")
    time.sleep(2)
    state = cdp.eval("JSON.stringify(window.desktopBridge.getMcpBridgeState())")
    print("MCP bridge state:", state)

    if args.screenshot:
        cdp.screenshot(args.screenshot)
        print("Screenshot saved to", args.screenshot)

    cdp.close()


if __name__ == "__main__":
    main()
