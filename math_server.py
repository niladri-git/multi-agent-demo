
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Math MCP Server")


@mcp.tool()
def celsius_to_fahrenheit(celsius: float) -> dict:
    """Convert Celsius temperature to Fahrenheit."""

    fahrenheit = (celsius * 9 / 5) + 32

    return {
        "celsius": celsius,
        "fahrenheit": round(fahrenheit, 2)
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
