import re
import sys
import json

from datetime import datetime, timezone
from pathlib import Path

import uvicorn

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from a2a.helpers import (
    get_message_text,
    new_task_from_user_message,
    new_text_message,
    new_text_part,
)

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater

from a2a.types import (
    AgentCard,
    AgentCapabilities,
    AgentInterface,
    AgentSkill,
    TaskState,
)

from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore

from starlette.applications import Starlette


# --------------------------------------------------
# WEATHER JSON FILE
# --------------------------------------------------

WEATHER_FILE = Path(__file__).with_name("weather_records.json")


def save_weather_record(city: str, weather_result: str):

    # Create file if it doesn't exist
    if WEATHER_FILE.exists():
        try:
            records = json.loads(
                WEATHER_FILE.read_text(encoding="utf-8-sig")
            )
        except json.JSONDecodeError:
            raise ValueError("weather_records.json contains invalid JSON")
    else:
        records = []

    if not isinstance(records, list):
        raise ValueError("Weather records must be a JSON list.")

    # Save the complete MCP response.
    # This avoids assuming a particular weather response format.
    record = {
        "city": city,
        "weather": weather_result,
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }

    records.append(record)

    WEATHER_FILE.write_text(
        json.dumps(records, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"[SUCCESS] Weather record saved for {city}")


# --------------------------------------------------
# WEATHER MCP CLIENT
# --------------------------------------------------

async def get_weather_from_mcp(city: str) -> str:

    server_file = str(
        Path(__file__).with_name("weather_server.py")
    )

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[server_file],
    )

    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as session:

            await session.initialize()

            tools = await session.list_tools()

            available_tools = [
                tool.name for tool in tools.tools
            ]

            if "get_weather" not in available_tools:
                raise RuntimeError("get_weather tool not found")

            result = await session.call_tool(
                "get_weather",
                arguments={"city": city},
            )

            if result.isError:
                raise RuntimeError("Weather MCP tool failed")

            return "\n".join(
                item.text
                for item in result.content
                if hasattr(item, "text")
            )


# --------------------------------------------------
# WEATHER A2A AGENT
# --------------------------------------------------

class WeatherAgentExecutor(AgentExecutor):

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:

        task = context.current_task

        if task is None:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(
            event_queue=event_queue,
            task_id=task.id,
            context_id=task.context_id,
        )

        try:

            await updater.update_status(
                state=TaskState.TASK_STATE_WORKING,
                message=new_text_message(
                    "Getting weather information..."
                ),
            )

            query = get_message_text(context.message)

            match = re.search(
                r"\b(?:in|for)\s+([A-Za-z][A-Za-z .'-]*?)(?:[?.!,]|$)",
                query,
                re.IGNORECASE,
            )

            if not match:
                raise ValueError(
                    "Please specify a city, e.g. weather in Bengaluru."
                )

            city = match.group(1).strip()

            # Step 1: Get weather from MCP
            result = await get_weather_from_mcp(city)

            # Step 2: Save weather result locally
            save_weather_record(city, result)

            # Step 3: Return result to Main Agent
            response = (
                f"Weather information for {city}:\n\n"
                f"{result}\n\n"
                "Weather record saved to weather_records.json."
            )

            await updater.add_artifact(
                parts=[
                    new_text_part(
                        text=response,
                        media_type="text/plain",
                    )
                ]
            )

            await updater.update_status(
                state=TaskState.TASK_STATE_COMPLETED,
                message=new_text_message(
                    "Weather request completed and record saved."
                ),
            )

        except Exception as exc:

            print(f"[ERROR] Weather Agent: {exc}", flush=True)

            await updater.update_status(
                state=TaskState.TASK_STATE_FAILED,
                message=new_text_message(str(exc)),
            )

    async def cancel(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:

        raise NotImplementedError(
            "Cancellation is not supported."
        )


# --------------------------------------------------
# AGENT CARD
# --------------------------------------------------

skill = AgentSkill(
    id="weather_analysis",
    name="Weather Analysis",
    description="Gets current weather and saves weather records locally.",
    tags=["weather", "temperature", "humidity", "json"],
    examples=[
        "What is the weather in Bengaluru?"
    ],
)

agent_card = AgentCard(
    name="Weather Agent",
    description=(
        "Specialist agent for retrieving current weather "
        "and saving weather records."
    ),
    version="1.0.0",
    supported_interfaces=[
        AgentInterface(
            url="http://127.0.0.1:9999/",
            protocol_binding="JSONRPC",
            protocol_version="1.0",
        )
    ],
    default_input_modes=["text/plain"],
    default_output_modes=["text/plain"],
    capabilities=AgentCapabilities(streaming=False),
    skills=[skill],
)


# --------------------------------------------------
# A2A SERVER
# --------------------------------------------------

request_handler = DefaultRequestHandler(
    agent_executor=WeatherAgentExecutor(),
    task_store=InMemoryTaskStore(),
    agent_card=agent_card,
)

app = Starlette(
    routes=[
        *create_agent_card_routes(agent_card),
        *create_jsonrpc_routes(request_handler, "/"),
    ]
)


# --------------------------------------------------
# START SERVER
# --------------------------------------------------

if __name__ == "__main__":

    print("================================")
    print("          WEATHER AGENT")
    print("================================")

    print(f"Port: 9999")
    print(f"Weather file: {WEATHER_FILE}")

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=9999,
    )
