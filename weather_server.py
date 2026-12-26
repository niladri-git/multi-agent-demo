import json

import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Weather MCP Server")


@mcp.tool()
async def get_weather(city: str) -> str:
    """Get the current temperature in Celsius for a city."""

    async with httpx.AsyncClient(timeout=20) as client:

        # Step 1: Convert city name into latitude and longitude
        geo_response = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={
                "name": city,
                "count": 1,
                "language": "en",
                "format": "json",
            },
        )
        geo_response.raise_for_status()

        locations = geo_response.json().get("results", [])

        if not locations:
            raise ValueError(f"City not found: {city}")

        location = locations[0]
        latitude = location["latitude"]
        longitude = location["longitude"]

        # Step 2: Get current weather
        weather_response = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": latitude,
                "longitude": longitude,
                "current": "temperature_2m",
            },
        )
        weather_response.raise_for_status()

        weather = weather_response.json()
        temperature = weather["current"]["temperature_2m"]

        return json.dumps({
            "city": location["name"],
            "temperature_celsius": temperature,
        })


if __name__ == "__main__":
    mcp.run()