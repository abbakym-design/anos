"""MCP tools for the ANOS declarative photo canvas."""

import json
import os
import socket
from typing import Literal

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("anos_canvas")


def request(action: str, **args) -> str:
    payload = {"action": action, **args}
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(34)
        connection.connect(os.environ["ANOS_CANVAS_SOCKET"])
        connection.sendall(json.dumps(payload, ensure_ascii=False).encode() + b"\n")
        with connection.makefile("rb") as stream:
            reply = json.loads(stream.readline(8192))
    if reply.get("error"):
        raise ValueError(reply["error"])
    return json.dumps(reply["result"], ensure_ascii=False)


@mcp.tool()
def show_screen(kind: Literal["timeline", "gallery"], title: str, photo_ids: list[str] | None = None) -> str:
    """Show the requested sample-photos screen. Use nile, night, everest, aurora, or omit IDs for all."""
    return request("canvas-show", kind=kind, title=title, ids=photo_ids)


@mcp.tool()
def wait_for_selection(screen_id: int) -> str:
    """Wait briefly for confirmation and return the selected photo IDs."""
    return request("canvas-selection", id=screen_id)


@mcp.tool()
def private_form_status() -> str:
    """Return whether the user finished the local masked test form."""
    return request("canvas-private-status")


if __name__ == "__main__":
    mcp.run(transport="stdio")
