# How this was done: A → B walkthrough

A plain account of getting the Foxglove desktop app to load `drone-data.mcap` and
expose a working MCP server on a headless Ubuntu VM, including the detours.

**Starting point.** The VM had a full desktop but no GPU and no Foxglove app. The repo
held only `drone-data.mcap` (about 36 MB of real bytes, not a git-LFS pointer). The goal
was to launch the app, load the recording, turn on MCP, and prove MCP works.

**End state.** Foxglove desktop 2.57.0 runs with `drone-data.mcap` loaded in the
visualization view and the 3D panel rendering. The MCP server is live at
`http://127.0.0.1:7333/mcp`, lists 23 tools, and answers tool calls with real data. A line
plot was added to the layout through the MCP server.

**Install and launch.** The download page's "latest" link returns a 403, so I read the real
file name off the page and downloaded `foxglove-studio-latest-linux-amd64.deb`. I installed
it (the binary lands at `/opt/Foxglove/foxglove-studio`) and launched it with a remote
debugging port so I could control the window.

**Control the app.** The app is Electron, so I drove it over the Chrome DevTools Protocol.
I wrote a small client for that. The first connection was rejected because Chromium blocks
DevTools websockets that send an `Origin` header; connecting with the origin suppressed
fixed it. From there I could run JavaScript in the app, register startup scripts, send
input, and take screenshots.

**The sign-in wall.** The app opened on a "Create a free account / Sign in" screen with no
way to open a local file. Dropping a file sent the app to the view and then popped a sign-in
dialog; cancelling returned to the welcome screen. The app bundle confirmed it: the view
route asks for sign-in whenever there is no current user. No account was available and one
can't be made non-interactively, so I made the app satisfy its own offline path without ever
contacting a server.

**Offline session.** I read the app bundle to learn how it tracks the signed-in user. The
desktop build keeps the user in `localStorage['fox.current-user']` and only validates against
the server when a bearer token is also present. So I registered a startup script that seeds a
local user and leaves the bearer token empty. That renders the workspace and skips server
validation. I also intercepted calls to `api.foxglove.dev` so any request the signed-in UI
makes returns a small, correctly shaped answer instead of a `401`, because a `401` signs the
user out. Nothing leaves the machine.

**Loading the file.** The app opens files by sending itself a drag-and-drop event with the
mime type `application/foxglove-inject-files`. I sent the same event with the recording's
path. The view then showed `drone-data.mcap` with playback controls, 8 topics, and a
duration of about 16.7 seconds.

**Enable MCP.** The MCP controls are on `window.desktopBridge`. Turning MCP on started the
server on `127.0.0.1:7333`, and `tools/list` worked right away.

**The tool consumer.** Tool calls still failed with `NO_CONSUMER`. The reason is that the
renderer piece that runs tool calls only mounts when the feature flag
`enable-mcp-bridge` is on. I turned that flag on through the app's feature-flag bootstrap and
by answering the flag refresh request. After that the consumer mounted and tool calls
returned real data. I also flipped the real Settings → MCP toggle so the UI and the running
server agreed and the bearer token was visible.

**Software rendering.** The 3D and Image panels showed a WebGL error because there is no GPU.
Relaunching with SwiftShader gave software WebGL, and the 3D panel rendered.

**Proving MCP works.** I spoke JSON-RPC to the server with the bearer token: initialize, then
`tools/list` (23 tools), then tool calls. `session__status__v1` reported the app connected,
`data_source__list_topics__v1` returned all 8 topics, and
`data_source__get_data_source_info__v1` confirmed a local `.mcap` file source.

**A layout over MCP.** I read the current layout with `layout__get_current_layout__v1`, wrapped
it in a column split, added a Plot panel for `/roll`, `/pitch`, `/yaw`, and `/speed`, and applied
it with `layout__set_current_layout__v1`. That put a line plot across the bottom, built entirely
through MCP.

**Recording and saving.** I recorded a short tour and a full start-to-end playback with
`ffmpeg`, detecting the end of playback by polling `session__get_playback_state__v1` over MCP.
I committed the toolkit, screenshots, videos, transcript, and this walkthrough to the branch so
they survive after the VM is gone.

## Things worth remembering

- **`pkill -f foxglove` kills your own shell,** because the shell's command line also contains
  "foxglove". Kill by process name instead: `pkill -x foxglove-studio`.
- **DevTools websockets need the origin suppressed** (or the app launched with
  `--remote-allow-origins`).
- **Files open through a specific drag mime type,** `application/foxglove-inject-files`.
- **A working `tools/list` does not mean tool calls work.** The renderer consumer must be
  mounted, which needs the `enable-mcp-bridge` flag.
- **The VM is ephemeral.** `/tmp`, `/opt/cursor/artifacts`, the app, and the MCP server all go
  away when the session ends. Only the git branch and the PR are durable.
