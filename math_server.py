import json

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Math MCP Server")


@mcp.tool()
def celsius_to_fahrenheit(celsius: float) -> str:
    """Convert Celsius temperature into Fahrenheit."""

    fahrenheit = (celsius * 9 / 5) + 32

    return json.dumps({
        "celsius": celsius,
        "fahrenheit": round(fahrenheit, 2),
    })


if __name__ == "__main__":
    mcp.run()