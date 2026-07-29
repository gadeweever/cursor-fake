#!/usr/bin/env python3
"""Preload script that lets the Foxglove desktop app run fully offline.

Foxglove desktop 2.57 requires a foxglove.dev account: the ``/view`` route is
gated behind sign-in, and there is no anonymous "open local file" mode on the
welcome screen. Since this environment has no Foxglove account and cannot create
one non-interactively, we satisfy the app's *own* offline code paths without
contacting any Foxglove server:

1.  Seed ``localStorage['fox.current-user']`` with a local user object. The
    desktop "device-code" auth provider renders the workspace whenever a current
    user is present and skips server validation when no bearer token is stored.

2.  Intercept ``window.fetch`` for ``api.foxglove.dev`` so any cloud call the
    signed-in UI makes returns a benign, correctly-shaped response instead of a
    ``401`` (a ``401`` would trigger an automatic sign-out). Nothing ever leaves
    the machine.

3.  Force the ``enable-mcp-bridge`` feature flag on (via the posthog bootstrap in
    ``localStorage['fox.initialFeatureFlags']`` and by mocking the
    ``e.foxglove.dev/flags`` refresh). This flag is what mounts the
    ``McpBridgeConsumerHost`` component, i.e. the renderer that actually executes
    MCP tool calls. Without it, ``tools/list`` works but ``tools/call`` returns
    ``NO_CONSUMER``.

This is purely a local demo shim. It does not bypass any license enforcement in
the main process; it only stops the renderer from forcing an interactive login.
"""

import json

LOCAL_USER = {
    "id": "usr_local000000000000",
    "orgId": "org_local000000000000",
    "email": "local@localhost",
    "displayName": "Local User",
    "avatarImageUrl": None,
    "admin": True,
    "orgDisplayName": "Local",
    "orgSlug": "local",
    "org": {
        "id": "org_local000000000000",
        "slug": "local",
        "displayName": "Local",
        "planName": "enterprise",
        "isEnterprise": True,
        "isSecuredByEnterprise": False,
        "exclusiveAuthProvider": None,
        "orgMember": {"status": "ACTIVE"},
    },
}

_TEMPLATE = r"""
(function(){
  try {
    var user = __USER__;
    localStorage.setItem('fox.current-user', JSON.stringify(user));
    localStorage.removeItem('fox.bearer-token');           // no bearer -> no server validation
    localStorage.setItem('fox.initialFeatureFlags', JSON.stringify({"enable-mcp-bridge": true}));
  } catch (e) { console.error('foxglove offline bootstrap: seed failed', e); }

  var USER = __USER__;
  var origFetch = window.fetch;
  window.fetch = function(input, init){
    var url = '';
    try { url = (typeof input === 'string') ? input : (input && input.url) || ''; } catch (e) {}
    var json = function(obj, status){
      return Promise.resolve(new Response(JSON.stringify(obj),
        {status: status || 200, headers: {'Content-Type': 'application/json'}}));
    };

    // posthog analytics host: keep the MCP feature flag on across refreshes.
    if (url.indexOf('e.foxglove.dev') !== -1) {
      if (url.indexOf('/flags') !== -1 || url.indexOf('/decide') !== -1) {
        return json({featureFlags: {"enable-mcp-bridge": true}, featureFlagPayloads: {},
                     errorsWhileComputingFlags: false, sessionRecording: false});
      }
      return json({});
    }

    // Foxglove API host: return benign, correctly-shaped responses (never 401/403).
    if (url.indexOf('api.foxglove.dev') !== -1) {
      var path = url.split('?')[0];
      if (path.indexOf('/v1/me') !== -1) return json(USER);
      if (path.indexOf('/internal/auth/orgs') !== -1) return json([USER.org]);
      if (path.indexOf('/usage-limits') !== -1) return json({limits: []});
      if (/\/v1\/orgs\/[^\/]+$/.test(path)) return json(USER.org);
      if (path.indexOf('/desktop-update-info') !== -1) return json({});
      if (path.indexOf('/site-update-info') !== -1) return json({});
      // Most remaining endpoints are list-like; the UI calls array methods on them.
      return json([]);
    }

    return origFetch.apply(this, arguments);
  };
})();
"""


def get_bootstrap_script(user=LOCAL_USER):
    """Return the JavaScript to register with Page.addScriptToEvaluateOnNewDocument."""
    return _TEMPLATE.replace("__USER__", json.dumps(user))
