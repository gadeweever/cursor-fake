# Foxglove desktop + MCP automation

This toolkit launches the Foxglove desktop app on a headless Ubuntu VM, loads
`drone-data.mcap`, opens the visualization view, turns on the built-in MCP
server, and checks that it works. It targets Foxglove desktop **2.57.0** on
Ubuntu (amd64).

## What each file does

| File | Purpose |
| --- | --- |
| `foxglove_cdp.py` | A small Chrome DevTools Protocol client that drives the app. |
| `auth_bootstrap.py` | A startup script that lets the app run offline, with no Foxglove account. |
| `run_foxglove.py` | The orchestrator: inject the bootstrap, load the `.mcap`, turn on MCP. |
| `mcp_client.py` | A standalone MCP client (`initialize`, `tools/list`, `tools/call`). |

The only dependency is `websocket-client` (see `requirements.txt`).

`WALKTHROUGH.md` is a plain, step-by-step account of how this was built, including
the detours. `session-transcript.json` is the full conversation transcript for the
Cloud Agent run that produced the toolkit, kept for provenance.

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
flags give software WebGL so 3D panels render without a GPU:

```bash
DISPLAY=:1 setsid /opt/Foxglove/foxglove-studio \
  --remote-debugging-port=9222 --no-sandbox --disable-gpu-sandbox \
  --disable-dev-shm-usage --use-gl=angle --use-angle=swiftshader \
  --enable-unsafe-swiftshader --ignore-gpu-blocklist \
  > /tmp/foxglove.log 2>&1 < /dev/null &
```

Then load the recording and turn on MCP:

```bash
python3 tools/foxglove-mcp/run_foxglove.py \
  --file "$(pwd)/drone-data.mcap" \
  --screenshot /tmp/foxglove-view.png
```

It prints the MCP server state, e.g.:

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

Foxglove desktop 2.57 requires a foxglove.dev account. The view is gated behind
sign-in, and the welcome screen offers no way to open a local file. To run without
an account, `auth_bootstrap.py` uses the app's own offline paths, and nothing
leaves the machine. It does three things:

- **Seeds a local user.** It writes a user to `fox.current-user` and leaves the
  bearer token empty. The app then renders the workspace and skips server
  validation.
- **Answers cloud calls locally.** It intercepts requests to `api.foxglove.dev` and
  returns small, correctly shaped responses, so a signed-in call never gets a `401`
  and never signs the user out.
- **Turns on the MCP feature flag.** It sets `enable-mcp-bridge` so the renderer
  mounts the piece that runs tool calls. Without it, `tools/list` works but
  `tools/call` returns `NO_CONSUMER`.

The MCP server itself is local only, on `127.0.0.1:7333`.

## Screenshots

Captured during the run (see `screenshots/`):

| File | Shows |
| --- | --- |
| `screenshots/01-signin-wall.png` | The 2.57 sign-in wall (why the offline bootstrap is needed). |
| `screenshots/02-view-loaded-3d.png` | `drone-data.mcap` loaded in the view with the 3D panel rendered (SwiftShader). |
| `screenshots/03-topics-list.png` | Topics tab listing all 8 topics with rates and message counts. |
| `screenshots/04-source-info-duration.png` | Source info: filename, start/end (playback duration). |
| `screenshots/05-mcp-settings-enabled.png` | Settings → MCP with the server on (endpoint + bearer token). |
| `screenshots/06-view-loaded-nogpu.png` | The same view before software WebGL (3D panel shows the WebGL error). |
| `screenshots/07-line-plot-bottom.png` | A line plot added at the bottom via the MCP `layout__set_current_layout__v1` tool. |

Videos:

- `screenshots/full-timeline-playback.mp4` — full timeline playback (start to end, ~16.7 s).
- `screenshots/session-demo.mp4` — short tour (Topics, Source info, playback, Settings → MCP).

![Recording loaded in the visualization view](screenshots/02-view-loaded-3d.png)

![MCP settings enabled](screenshots/05-mcp-settings-enabled.png)

![Line plot added at the bottom via MCP](screenshots/07-line-plot-bottom.png)

## Verified results (drone-data.mcap)

- **Data source:** `drone-data.mcap` (kind `file`, subtype `mcap`).
- **Playback range:** 2024-04-05 17:32:04.852 → 17:32:21.557 GMT (~16.7 s).
- **8 topics:**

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

- **MCP:** the server "Foxglove 2.57.0" runs at `http://127.0.0.1:7333/mcp`,
  `tools/list` returns **23 tools** (navigation, session, data_source, layout,
  user_script, and search families), and `session__status__v1` reports the app
  connected.
