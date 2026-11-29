"""Start pyghidra-mcp with a time limit on open connections at shutdown.

An MCP client may keep a subscriptions/listen stream open: without a limit,
uvicorn waits for it forever and the Ghidra project is never saved.
pyghidra-mcp 0.3.0 does not expose the setting, so it is injected here.
The project is saved only if the server is stopped with SIGINT (see stop.sh).
"""
import sys

import uvicorn
from pyghidra_mcp.server import main

_init = uvicorn.Config.__init__


def _init_with_timeout(self, *args, **kwargs):
    kwargs.setdefault("timeout_graceful_shutdown", 3)
    _init(self, *args, **kwargs)


uvicorn.Config.__init__ = _init_with_timeout
sys.argv[0] = "pyghidra-mcp"
main()
