
import re
import sys
import asyncio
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

            # Discover available MCP tools
            tools = await session.list_tools()

            available_tools = [
                tool.name for tool in tools.tools
            ]

            if "get_weather" not in available_tools:
                raise RuntimeError("get_weather tool not found")

            # Call MCP tool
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
                message=new_text_message("Getting weather information..."),
            )

            query = get_message_text(context.message)

            # Extract city after "in" or "for"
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

            result = await get_weather_from_mcp(city)

            await updater.add_artifact(
                parts=[
                    new_text_part(
                        text=result,
                        media_type="text/plain",
                    )
                ]
            )

            await updater.update_status(
                state=TaskState.TASK_STATE_COMPLETED,
                message=new_text_message("Weather request completed."),
            )

        except Exception as exc:

            await updater.update_status(
                state=TaskState.TASK_STATE_FAILED,
                message=new_text_message(str(exc)),
            )

    async def cancel(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        raise NotImplementedError("Cancellation is not supported.")


skill = AgentSkill(
    id="weather_analysis",
    name="Weather Analysis",
    description="Gets current weather information for a city.",
    tags=["weather", "temperature", "humidity"],
    examples=["What is the weather in Bengaluru?"],
)

agent_card = AgentCard(
    name="Weather Agent",
    description="Specialist agent for retrieving current weather.",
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


if __name__ == "__main__":
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=9999,
    )
