# Foxglove desktop + MCP automation

This toolkit launches the Foxglove desktop app on a headless Ubuntu VM desktop,
loads `drone-data.mcap`, opens the visualization view, enables the built-in
**MCP server**, and verifies it end to end.

It was written for Foxglove desktop **2.57.0** on Ubuntu (amd64).

## What each script does

| File | Purpose |
| --- | --- |
| `foxglove_cdp.py` | Minimal Chrome DevTools Protocol client (drives the Electron renderer). |
| `auth_bootstrap.py` | Preload script that lets the app run fully offline (no Foxglove account). |
| `run_foxglove.py` | Orchestrator: inject bootstrap, load the `.mcap`, enable MCP. |
| `mcp_client.py` | Standalone MCP JSON-RPC client (`initialize`, `tools/list`, `tools/call`). |

Only dependency: `websocket-client` (see `requirements.txt`).

`session-transcript.json` is the full conversation transcript for the Cloud
Agent run that produced this toolkit (fetched via the Cursor cloud MCP), kept
here for provenance. `WALKTHROUGH.md` is a bullet-pointed A → B account of how it
was built, including the dead-ends.

## Prerequisites

1. Install the desktop app (Ubuntu/amd64):

   ```bash
   curl -fL -o /tmp/foxglove.deb \
     "https://get.foxglove.dev/desktop/latest/foxglove-studio-latest-linux-amd64.deb"
   sudo apt-get update && sudo apt-get install -y /tmp/foxglove.deb
   ```

   The binary lands at `/opt/Foxglove/foxglove-studio`.

2. Make sure `drone-data.mcap` is real bytes (> 1 MB), not a git-LFS pointer:

   ```bash
   ls -l drone-data.mcap    # ~36 MB
   # If it is an LFS pointer:  git lfs pull --include "drone-data.mcap"
   ```

3. `pip install -r requirements.txt`

## Run it

Launch the app on the VM desktop with a remote debugging port. The SwiftShader
flags provide software WebGL so 3D panels render without a GPU:

```bash
DISPLAY=:1 setsid /opt/Foxglove/foxglove-studio \
  --remote-debugging-port=9222 --no-sandbox --disable-gpu-sandbox \
  --disable-dev-shm-usage --use-gl=angle --use-angle=swiftshader \
  --enable-unsafe-swiftshader --ignore-gpu-blocklist \
  > /tmp/foxglove.log 2>&1 < /dev/null &
```

Then load the recording and enable MCP:

```bash
python3 tools/foxglove-mcp/run_foxglove.py \
  --file "$(pwd)/drone-data.mcap" \
  --screenshot /tmp/foxglove-view.png
```

It prints the MCP bridge state, e.g.:

```
MCP bridge state: {"running":true,"url":"http://127.0.0.1:7333/mcp","token":"<bearer-token>"}
```

Finally, confirm MCP works:

```bash
python3 tools/foxglove-mcp/mcp_client.py <bearer-token>                       # tools/list
python3 tools/foxglove-mcp/mcp_client.py <bearer-token> session__status__v1   # a tool call
python3 tools/foxglove-mcp/mcp_client.py <bearer-token> data_source__list_topics__v1
```

## Why the offline bootstrap is needed

Foxglove desktop 2.57 requires a foxglove.dev account: the `/view` route is gated
behind sign-in and the welcome screen offers no anonymous "open local file"
option. To run locally without an account, `auth_bootstrap.py` uses the app's own
offline code paths (documented in that file):

* seeds a local `fox.current-user` so the device-code auth provider renders the
  workspace (and skips server validation because no bearer token is stored);
* mocks `api.foxglove.dev` responses so signed-in cloud calls never return `401`
  (a `401` would auto sign-out);
* forces the `enable-mcp-bridge` feature flag on so the renderer mounts the
  `McpBridgeConsumerHost` that executes MCP tool calls — otherwise `tools/list`
  works but `tools/call` returns `NO_CONSUMER`.

Nothing leaves the machine; the MCP server itself is local-only on
`127.0.0.1:7333`.

## Screenshots

Captured during the run (see `screenshots/`):

| File | Shows |
| --- | --- |
| `screenshots/01-signin-wall.png` | The 2.57 sign-in wall (why the offline bootstrap is needed). |
| `screenshots/02-view-loaded-3d.png` | `drone-data.mcap` loaded in `/view` with the 3D panel rendered (SwiftShader). |
| `screenshots/03-topics-list.png` | Topics tab listing all 8 topics with rates and message counts. |
| `screenshots/04-source-info-duration.png` | Source info: filename, start/end (playback duration). |
| `screenshots/05-mcp-settings-enabled.png` | Settings → MCP with the server enabled (endpoint + bearer token). |
| `screenshots/06-view-loaded-nogpu.png` | Same view before software WebGL was enabled (3D panel shows the WebGL error). |
| `screenshots/07-line-plot-bottom.png` | A line plot added at the bottom via the MCP `layout__set_current_layout__v1` tool. |

Videos:

* `screenshots/full-timeline-playback.mp4` — full timeline playback (start → end, ~16.7 s).
* `screenshots/session-demo.mp4` — short tour (Topics, Source info, playback, Settings → MCP).

![Recording loaded in the visualization view](screenshots/02-view-loaded-3d.png)

![MCP settings enabled](screenshots/05-mcp-settings-enabled.png)

![Line plot added at the bottom via MCP](screenshots/07-line-plot-bottom.png)

## Verified results (drone-data.mcap)

* **Data source:** `drone-data.mcap` (kind `file`, subtype `mcap`).
* **Playback range:** 2024-04-05 17:32:04.852 → 17:32:21.557 GMT (~16.7 s).
* **8 topics:**

  | topic | schema | encoding | messages |
  | --- | --- | --- | --- |
  | `/groundtruth/pose` | `geometry_msgs/msg/PoseStamped` | cdr | 7524 |
  | `/path` | `nav_msgs/msg/Path` | cdr | 168 |
  | `/pitch` | `std_msgs/msg/Float64` | cdr | 168 |
  | `/pose_stamped` | `geometry_msgs/msg/PoseStamped` | cdr | 168 |
  | `/roll` | `std_msgs/msg/Float64` | cdr | 168 |
  | `/speed` | `std_msgs/msg/Float64` | cdr | 168 |
  | `/tf` | `tf2_msgs/msg/TFMessage` | cdr | 168 |
  | `/yaw` | `std_msgs/msg/Float64` | cdr | 168 |

* **MCP:** server "Foxglove 2.57.0" at `http://127.0.0.1:7333/mcp`,
  `tools/list` returns **23 tools** (navigation, session, data_source, layout,
  user_script, search families), and `session__status__v1` reports
  `bridgeRunning: true, appConnected: true`.
