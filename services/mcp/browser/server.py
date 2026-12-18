"""MCP tools for YouTube in the active browser tab."""

import json
import os
import socket
from typing import Literal

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("anos_browser")


def request(action: str, **args) -> str:
    payload = {"action": action}
    with socket.socket(socket.AF_UNIX) as connection:
        payload.update(args)
        connection.settimeout(34)
        connection.connect(os.environ["ANOS_BROWSER_SOCKET"])
        connection.sendall(json.dumps(payload).encode() + b"\n")
        with connection.makefile("rb") as stream:
            reply = json.loads(stream.readline(8192))
    if reply.get("error"):
        raise ValueError(reply["error"])
    return json.dumps({"untrusted_browser_data": reply["result"]}, ensure_ascii=False)


if os.environ.get("ANOS_STAGE3_TOOLS") == "1":
    @mcp.tool()
    def youtube_search(query: str) -> str:
        """Search public videos on YouTube. Use only if the user requested a YouTube search."""
        return request("youtube", operation="search", value=query)

    @mcp.tool()
    def youtube_results() -> str:
        """Read public titles and video IDs in the active, authorised YouTube results tab."""
        return request("youtube", operation="results")

    @mcp.tool()
    def youtube_open(video_id: str) -> str:
        """Open a video by ID from the current public results when the user requested it."""
        return request("youtube", operation="open-result", value=video_id)

    @mcp.tool()
    def youtube_playback(operation: Literal["pause", "play"]) -> str:
        """Pause or resume the active YouTube player on explicit user request."""
        return request("youtube", operation=operation)


if __name__ == "__main__":
    mcp.run(transport="stdio")
