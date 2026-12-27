
import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Weather MCP Server")


@mcp.tool()
async def get_weather(city: str) -> dict:
    """Get the current weather for a city."""

    async with httpx.AsyncClient(timeout=20) as client:

        # Find city coordinates
        geo_response = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={
                "name": city,
                "count": 1,
                "language": "en",
                "format": "json"
            }
        )
        geo_response.raise_for_status()
        geo_data = geo_response.json()

        if not geo_data.get("results"):
            return {"error": f"City not found: {city}"}

        location = geo_data["results"][0]

        latitude = location["latitude"]
        longitude = location["longitude"]

        # Get current weather
        weather_response = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": latitude,
                "longitude": longitude,
                "current": "temperature_2m,relative_humidity_2m,weather_code"
            }
        )
        weather_response.raise_for_status()

        weather_data = weather_response.json()
        current = weather_data["current"]

        return {
            "city": location["name"],
            "country": location.get("country", ""),
            "temperature_celsius": current["temperature_2m"],
            "humidity": current["relative_humidity_2m"],
            "weather_code": current["weather_code"]
        }


if __name__ == "__main__":
    mcp.run(transport="stdio")
