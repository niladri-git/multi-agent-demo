import os
import json
import httpx
from pathlib import Path

import uvicorn

from dotenv import load_dotenv

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from starlette.applications import Starlette

from a2a.helpers import (
    new_task_from_user_message,
    new_text_message,
    new_text_part,
)

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater

from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    TaskState,
)


# ============================================================
# 1. LOAD ENVIRONMENT CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

GITHUB_OWNER = os.getenv("GITHUB_OWNER")
GITHUB_REPO = os.getenv("GITHUB_REPO")
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main")

GITHUB_TOKEN = os.getenv("GITHUB_PERSONAL_ACCESS_TOKEN")

GITHUB_FILE_PATH = os.getenv(
    "GITHUB_FILE_PATH",
    "weather_records.json"
)

WEATHER_RECORDS_FILE = os.getenv(
    "WEATHER_RECORDS_FILE",
    "weather_records.json"
)

GITHUB_MCP_URL = "https://api.githubcopilot.com/mcp/"

HOST = "127.0.0.1"
PORT = 9997


# ============================================================
# 2. VALIDATE CONFIGURATION
# ============================================================

def validate_configuration():

    required_values = {
        "GITHUB_OWNER": GITHUB_OWNER,
        "GITHUB_REPO": GITHUB_REPO,
        "GITHUB_PERSONAL_ACCESS_TOKEN": GITHUB_TOKEN,
    }

    missing = [
        key
        for key, value in required_values.items()
        if not value
    ]

    if missing:
        raise ValueError(
            "Missing configuration in .env: "
            + ", ".join(missing)
        )


# ============================================================
# 3. FIND WEATHER RECORDS FILE
# ============================================================

def find_weather_file():

    configured_path = Path(WEATHER_RECORDS_FILE)

    if configured_path.is_absolute():
        candidates = [configured_path]
    else:
        candidates = [
            BASE_DIR / configured_path,
            Path.cwd() / configured_path,
        ]

    for candidate in candidates:

        if candidate.is_file():
            return candidate

    raise FileNotFoundError(
        f"Weather records file not found: "
        f"{WEATHER_RECORDS_FILE}"
    )


# ============================================================
# 4. READ WEATHER RECORDS
# ============================================================

def read_weather_records():

    file_path = find_weather_file()

    print(f"Reading local file: {file_path}")

    with file_path.open(
        "r",
        encoding="utf-8-sig"
    ) as file:

        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError(
            "weather_records.json must contain a JSON list."
        )

    return json.dumps(data, indent=4, ensure_ascii=False)


# ============================================================
# 5. CONNECT TO GITHUB REMOTE MCP SERVER
# ============================================================

async def upload_file_to_github(file_content):

    print("\nConnecting to GitHub Remote MCP Server...")

    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}"
    }

    # This MCP SDK version accepts an httpx.AsyncClient rather than
    # separate headers/timeout arguments in streamable_http_client().
    async with httpx.AsyncClient(
        headers=headers,
        timeout=httpx.Timeout(120.0),
    ) as http_client:

        async with streamable_http_client(
            GITHUB_MCP_URL,
            http_client=http_client,
        ) as (read_stream, write_stream, _):

            async with ClientSession(
                read_stream,
                write_stream
            ) as session:

                # Initialize MCP session
                await session.initialize()

                print("Connected to GitHub MCP Server.")

                # Discover available MCP tools
                print("\nDiscovering GitHub MCP tools...")

                tools_response = await session.list_tools()

                available_tools = [
                    tool.name
                    for tool in tools_response.tools
                ]

                print("\nAvailable GitHub MCP tools:")

                for tool_name in available_tools:
                    print(f" - {tool_name}")

                # Verify push_files tool
                if "push_files" not in available_tools:

                    raise RuntimeError(
                        "GitHub MCP tool 'push_files' is unavailable."
                    )

                # Prepare upload arguments
                arguments = {
                    "owner": GITHUB_OWNER,
                    "repo": GITHUB_REPO,
                    "branch": GITHUB_BRANCH,
                    "message": "Add weather records",
                    "files": [
                        {
                            "path": GITHUB_FILE_PATH,
                            "content": file_content,
                        }
                    ],
                }

                print("\nCalling GitHub MCP push_files...")

                # Execute GitHub MCP tool
                result = await session.call_tool(
                    "push_files",
                    arguments=arguments
                )

                if result.isError:

                    raise RuntimeError(
                        "GitHub MCP returned an error: "
                        + str(result.content)
                    )

                response_text = "\n".join(
                    item.text
                    for item in (result.content or [])
                    if hasattr(item, "text")
                )

                print("\nGitHub MCP response:")
                print(response_text)

                return (
                    response_text
                    or "GitHub MCP upload completed."
                )


# ============================================================
# 6. GITHUB AGENT EXECUTOR
# ============================================================

class GitHubAgentExecutor(AgentExecutor):

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ):

        task = context.current_task

        # Create a new A2A task if necessary
        if task is None:

            task = new_task_from_user_message(
                context.message
            )

            await event_queue.enqueue_event(task)

        updater = TaskUpdater(
            event_queue=event_queue,
            task_id=task.id,
            context_id=task.context_id,
        )

        try:

            print("\n================================")
            print("GITHUB AGENT RECEIVED REQUEST")
            print("================================")

            instruction = context.get_user_input()

            print(f"Instruction: {instruction}")

            # Update task status
            await updater.update_status(
                state=TaskState.TASK_STATE_WORKING,
                message=new_text_message(
                    "GitHub Agent is processing the upload."
                ),
            )

            # Validate environment configuration
            validate_configuration()

            # Read local weather records
            file_content = read_weather_records()

            # Upload using GitHub MCP
            upload_result = await upload_file_to_github(
                file_content
            )

            # Prepare successful response
            final_response = (
                "GitHub upload completed successfully.\n\n"
                f"Repository: {GITHUB_OWNER}/{GITHUB_REPO}\n"
                f"Branch: {GITHUB_BRANCH}\n"
                f"File: {GITHUB_FILE_PATH}\n\n"
                f"MCP Response:\n{upload_result}"
            )

            # Add response as A2A artifact
            await updater.add_artifact(
                parts=[
                    new_text_part(
                        final_response,
                        media_type="text/plain",
                    )
                ],
                name="github_upload_result",
            )

            # Mark task as completed and send the final text response
            await updater.complete(
                message=new_text_message(final_response)
            )

            print("\nGitHub upload completed successfully.")

        except Exception as error:

            error_message = (
                f"GitHub Agent failed: {str(error)}"
            )

            print("\n" + error_message)

            # Mark A2A task as failed
            await updater.update_status(
                state=TaskState.TASK_STATE_FAILED,
                message=new_text_message(error_message),
            )

    async def cancel(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ):

        raise NotImplementedError(
            "GitHub upload cancellation is not supported."
        )


# ============================================================
# 7. DEFINE A2A AGENT SKILL
# ============================================================

github_skill = AgentSkill(
    id="github_upload",
    name="GitHub Upload",
    description=(
        "Uploads local weather records JSON files "
        "to a GitHub repository using GitHub MCP."
    ),
    tags=[
        "github",
        "upload",
        "repository",
        "mcp",
    ],
    examples=[
        "Upload weather_records.json to GitHub."
    ],
    input_modes=["text/plain"],
    output_modes=["text/plain"],
)


# ============================================================
# 8. DEFINE A2A AGENT CARD
# ============================================================

agent_card = AgentCard(
    name="GitHub Agent",

    description=(
        "Specialist agent for uploading files "
        "to GitHub using the remote GitHub MCP server."
    ),

    supported_interfaces=[
        AgentInterface(
            url=f"http://{HOST}:{PORT}/",
            protocol_binding="JSONRPC",
            protocol_version="1.0",
        )
    ],

    version="1.0.0",

    default_input_modes=["text/plain"],
    default_output_modes=["text/plain"],

    capabilities=AgentCapabilities(
        streaming=True
    ),

    skills=[github_skill],
)


# ============================================================
# 9. CREATE A2A REQUEST HANDLER
# ============================================================

request_handler = DefaultRequestHandler(
    agent_executor=GitHubAgentExecutor(),
    task_store=InMemoryTaskStore(),
    agent_card=agent_card,
)


# ============================================================
# 10. CREATE STARLETTE APPLICATION
# ============================================================

app = Starlette(
    routes=[
        *create_agent_card_routes(agent_card),

        *create_jsonrpc_routes(
            request_handler,
            "/",
        ),
    ]
)


# ============================================================
# 11. START GITHUB AGENT SERVER
# ============================================================

if __name__ == "__main__":

    print("\n================================")
    print("          GITHUB AGENT")
    print("================================")

    print(f"Repository: {GITHUB_OWNER}/{GITHUB_REPO}")
    print(f"Branch: {GITHUB_BRANCH}")
    print(f"Server: http://{HOST}:{PORT}")

    # Do not print the GitHub token

    uvicorn.run(
        app,
        host=HOST,
        port=PORT,
        log_level="info",
    )
