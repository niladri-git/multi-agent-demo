import asyncio
import json
import re
import sys
from contextlib import AsyncExitStack
from pathlib import Path

import uvicorn
from starlette.applications import Starlette

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from a2a.helpers import get_message_text, new_text_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
)


BASE_DIR = Path(__file__).resolve().parent


def extract_city(question: str) -> str:
    """Extract a city from a question such as:
    'Get current weather in Bengaluru and convert it to Fahrenheit.'
    """

    match = re.search(
        r"\bin\s+([A-Za-z][A-Za-z .'-]*?)(?:\s+and\b|[?.!,]|$)",
        question,
        re.IGNORECASE,
    )

    if match:
        return match.group(1).strip()

    return "Bengaluru"


def get_text_from_mcp_result(result) -> str:
    """Extract text returned by an MCP tool."""

    if result.isError:
        raise RuntimeError("An MCP tool returned an error.")

    for item in result.content:
        if hasattr(item, "text"):
            return item.text

    raise RuntimeError("The MCP tool returned no text result.")


class WeatherAgentExecutor(AgentExecutor):

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:

        try:
            # 1. Read the incoming A2A request
            question = get_message_text(context.message)
            city = extract_city(question)

            print(f"\nReceived request: {question}")
            print(f"Extracted city: {city}")

            # 2. Start both MCP servers and connect to them
            async with AsyncExitStack() as stack:

                # Weather MCP server
                weather_parameters = StdioServerParameters(
                    command=sys.executable,
                    args=[str(BASE_DIR / "weather_server.py")],
                )

                weather_read, weather_write = await stack.enter_async_context(
                    stdio_client(weather_parameters)
                )

                weather_session = await stack.enter_async_context(
                    ClientSession(weather_read, weather_write)
                )

                await weather_session.initialize()

                # Math MCP server
                math_parameters = StdioServerParameters(
                    command=sys.executable,
                    args=[str(BASE_DIR / "math_server.py")],
                )

                math_read, math_write = await stack.enter_async_context(
                    stdio_client(math_parameters)
                )

                math_session = await stack.enter_async_context(
                    ClientSession(math_read, math_write)
                )

                await math_session.initialize()

                # 3. Discover available MCP tools
                weather_tools = await weather_session.list_tools()
                math_tools = await math_session.list_tools()

                print(
                    "Weather MCP tools:",
                    [tool.name for tool in weather_tools.tools],
                )

                print(
                    "Math MCP tools:",
                    [tool.name for tool in math_tools.tools],
                )

                # 4. Call the Weather MCP tool
                print("\nCalling Weather MCP tool...")

                weather_result = await weather_session.call_tool(
                    "get_weather",
                    {"city": city},
                )

                weather_data = json.loads(
                    get_text_from_mcp_result(weather_result)
                )

                temperature_c = float(
                    weather_data["temperature_celsius"]
                )

                print("Weather result:", weather_data)

                # 5. Call the Math MCP tool
                print("\nCalling Math MCP tool...")

                math_result = await math_session.call_tool(
                    "celsius_to_fahrenheit",
                    {"celsius": temperature_c},
                )

                math_data = json.loads(
                    get_text_from_mcp_result(math_result)
                )

                print("Math result:", math_data)

            # 6. Prepare the final answer
            answer = (
                f"Current weather in {weather_data['city']}:\n"
                f"Temperature: {temperature_c}°C\n"
                f"Temperature in Fahrenheit: "
                f"{math_data['fahrenheit']}°F"
            )

            print("\nSending answer back through A2A...")

        except Exception as exc:
            answer = f"Sorry, the Weather Agent encountered an error: {exc}"

        # 7. Send one A2A response message to the Main Agent
        await event_queue.enqueue_event(
            new_text_message(answer)
        )

    async def cancel(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        raise NotImplementedError("Cancellation is not implemented.")


# Describe the Weather Agent to other agents
agent_card = AgentCard(
    name="Weather Agent",
    description=(
        "Gets current weather information and converts "
        "temperature from Celsius to Fahrenheit."
    ),
    version="1.0.0",
    supported_interfaces=[
        AgentInterface(
            protocol_binding="JSONRPC",
            url="http://127.0.0.1:9999/",
        )
    ],
    default_input_modes=["text/plain"],
    default_output_modes=["text/plain"],
    capabilities=AgentCapabilities(),
    skills=[
        AgentSkill(
            id="weather_analysis",
            name="Weather Analysis",
            description=(
                "Gets the current temperature for a city "
                "and converts it to Fahrenheit."
            ),
            tags=["weather", "temperature", "conversion"],
            examples=[
                "Get current weather in Bengaluru and convert it to Fahrenheit."
            ],
        )
    ],
)


# Create the A2A request handler
request_handler = DefaultRequestHandler(
    agent_executor=WeatherAgentExecutor(),
    task_store=InMemoryTaskStore(),
    agent_card=agent_card,
)

# Create the A2A HTTP routes
app = Starlette(
    routes=[
        *create_agent_card_routes(agent_card),
        *create_jsonrpc_routes(request_handler, "/"),
    ]
)


if __name__ == "__main__":
    print("Starting Weather A2A Agent...")
    print("Agent Card: http://127.0.0.1:9999/.well-known/agent-card.json")

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=9999,
    )