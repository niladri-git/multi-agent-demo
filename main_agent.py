import asyncio
import uuid
import re
import json
import httpx

from a2a.client import A2ACardResolver, create_client, ClientConfig
from a2a.types import Message, Part, Role, SendMessageRequest, TaskState


# ============================================================
# AGENT CONFIGURATION
# ============================================================

AGENTS = {
    "weather_agent": {
        "url": "http://127.0.0.1:9999",
        "enabled": True,
    },

    "math_agent": {
        "url": "http://127.0.0.1:9998",
        "enabled": False,
    },

    "github_agent": {
        "url": "http://127.0.0.1:9997",
        "enabled": True,
    },
}


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def get_message_text(message):
    """Extract text from an A2A message."""

    if not message or not getattr(message, "parts", None):
        return ""

    texts = []

    for part in message.parts:
        text = getattr(part, "text", None)

        if text is None:
            root = getattr(part, "root", None)
            text = getattr(root, "text", None)

        if text:
            texts.append(text)

    return "\n".join(texts)


def get_artifact_text(artifact):
    """Extract text from an A2A artifact."""

    if not artifact or not getattr(artifact, "parts", None):
        return ""

    texts = []

    for part in artifact.parts:
        text = getattr(part, "text", None)

        if text is None:
            root = getattr(part, "root", None)
            text = getattr(root, "text", None)

        if text:
            texts.append(text)

    return "\n".join(texts)


def is_task_state(state, expected_state):
    """Compare Protocol Buffers task-state enum values."""

    return state is not None and state == expected_state


# ============================================================
# WORKFLOW RESULT FORMATTING
# ============================================================

def extract_json_object(text):
    """Extract a JSON object embedded in an agent response."""

    if not text:
        return None

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1 or end < start:
        return None

    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None


def format_weather_summary(weather_response):
    """Create a short weather summary from the Weather Agent response."""

    data = extract_json_object(weather_response)

    if not isinstance(data, dict):
        return weather_response.strip()

    city = data.get("city", "Unknown")
    country = data.get("country", "")
    temperature = data.get("temperature_celsius")
    humidity = data.get("humidity")
    weather_code = data.get("weather_code")

    location = f"{city}, {country}" if country else city
    lines = [f"Location: {location}"]

    if temperature is not None:
        lines.append(f"Temperature: {temperature}°C")

    if humidity is not None:
        lines.append(f"Humidity: {humidity}%")

    if weather_code is not None:
        lines.append(f"Weather code: {weather_code}")

    lines.append("Local file: weather_records.json")

    return "\n".join(lines)


def format_github_summary(github_response):
    """Show upload details without dumping the complete MCP response."""

    repository_match = re.search(
        r"Repository:\s*(.+)", github_response
    )
    branch_match = re.search(
        r"Branch:\s*(.+)", github_response
    )
    file_match = re.search(
        r"File:\s*(.+)", github_response
    )

    data = extract_json_object(github_response)
    commit_sha = None

    if isinstance(data, dict):
        commit_sha = (data.get("object") or {}).get("sha")

    lines = ["Upload status: Successful"]

    if repository_match:
        lines.append(f"Repository: {repository_match.group(1).strip()}")

    if branch_match:
        lines.append(f"Branch: {branch_match.group(1).strip()}")

    if file_match:
        lines.append(f"File: {file_match.group(1).strip()}")

    if commit_sha:
        lines.append(f"Commit: {commit_sha}")

    return "\n".join(lines)


# ============================================================
# AGENT DISCOVERY
# ============================================================

async def discover_agents():

    print("\nDiscovering available agents...")

    discovered_agents = {}

    async with httpx.AsyncClient(timeout=30.0) as httpx_client:

        for agent_id, config in AGENTS.items():

            # Skip agents that are disabled
            if not config["enabled"]:
                print(f"\nSkipping {agent_id}: Disabled")
                continue

            base_url = config["url"]

            print(f"\nDiscovering {agent_id}...")

            try:
                resolver = A2ACardResolver(
                    httpx_client=httpx_client,
                    base_url=base_url
                )

                agent_card = await resolver.get_agent_card()

                discovered_agents[agent_id] = agent_card

                print(f"Discovered: {agent_card.name}")
                print(f"Description: {agent_card.description}")

                if agent_card.skills:
                    for skill in agent_card.skills:
                        print(f"Skill: {skill.name}")

            except Exception as error:
                print(f"Could not discover {agent_id}: {error}")

    return discovered_agents


# ============================================================
# REQUEST CLASSIFICATION
# ============================================================

def is_weather_request(question):

    question = question.lower()

    return any(
        keyword in question
        for keyword in [
            "weather",
            "temperature in",
            "forecast"
        ]
    )


def is_github_request(question):

    question = question.lower()

    has_github = "github" in question

    has_action = any(
        keyword in question
        for keyword in [
            "save",
            "upload",
            "push",
            "store"
        ]
    )

    return has_github and has_action


def extract_city(question):

    match = re.search(
        r"\b(?:in|for)\s+(.+?)(?:\s+and\s+(?:save|upload|push|store).*)?$",
        question,
        re.IGNORECASE
    )

    if match:
        return match.group(1).strip(" .,?!")

    return None


# ============================================================
# CONTACT AN AGENT
# ============================================================

async def contact_agent(agent_card, instruction):

    print(f"\nSending request to: {agent_card.name}")
    print(f"Instruction: {instruction}")

    timeout = httpx.Timeout(120.0)

    async with httpx.AsyncClient(timeout=timeout) as httpx_client:

        client_config = ClientConfig(
            httpx_client=httpx_client,
            streaming=True
        )

        client = await create_client(
            agent_card,
            client_config
        )

        message = Message(
            role=Role.ROLE_USER,
            parts=[Part(text=instruction)],
            message_id=str(uuid.uuid4())
        )

        request = SendMessageRequest(message=message)

        answer_parts = []
        saw_task = False
        task_completed = False
        task_failed = False

        def add_text(value):
            if value and value.strip():
                answer_parts.append(value.strip())

        def collect_task(task):

            nonlocal saw_task
            nonlocal task_completed
            nonlocal task_failed

            saw_task = True

            # Collect artifacts
            for artifact in getattr(task, "artifacts", []) or []:
                add_text(get_artifact_text(artifact))

            # Collect conversation history
            for history_message in getattr(task, "history", []) or []:
                add_text(get_message_text(history_message))

            # Collect final status message
            status = getattr(task, "status", None)

            if status:

                add_text(
                    get_message_text(
                        getattr(status, "message", None)
                    )
                )

                state = getattr(status, "state", None)

                if is_task_state(
                    state,
                    TaskState.TASK_STATE_COMPLETED
                ):
                    task_completed = True

                elif is_task_state(
                    state,
                    TaskState.TASK_STATE_FAILED
                ):
                    task_failed = True

        try:

            async for chunk in client.send_message(request):

                # A2A ClientEvent may wrap its event in root
                event = getattr(chunk, "root", chunk)

                # Handle a task event
                if getattr(event, "artifacts", None) is not None:
                    collect_task(event)

                # Handle wrapped task response
                task = getattr(event, "task", None)

                if task is not None:
                    collect_task(task)

                # Handle direct message
                direct_message = getattr(event, "message", None)

                if direct_message is not None:
                    add_text(get_message_text(direct_message))

                # Handle direct artifact update
                artifact = getattr(event, "artifact", None)

                if artifact is not None:
                    add_text(get_artifact_text(artifact))

                # Handle direct task status update
                status_update = getattr(event, "status_update", None)

                if status_update is not None:

                    status = getattr(
                        status_update,
                        "status",
                        None
                    )

                    if status:

                        add_text(
                            get_message_text(
                                getattr(status, "message", None)
                            )
                        )

                        state = getattr(status, "state", None)

                        if is_task_state(
                            state,
                            TaskState.TASK_STATE_COMPLETED
                        ):
                            task_completed = True

                        elif is_task_state(
                            state,
                            TaskState.TASK_STATE_FAILED
                        ):
                            task_failed = True

                    if getattr(status_update, "final", False):
                        task_completed = True

                # Handle direct task object
                if (
                    hasattr(event, "status")
                    and hasattr(event, "id")
                    and not hasattr(event, "task")
                ):
                    collect_task(event)

        finally:
            await client.close()

        answer = "\n".join(
            dict.fromkeys(answer_parts)
        ).strip()

        if task_failed:
            raise RuntimeError(
                f"{agent_card.name} reported task failure."
            )

        if saw_task and not task_completed:
            raise RuntimeError(
                f"{agent_card.name} did not confirm task completion."
            )

        if not answer:
            answer = (
                "Agent completed the request, "
                "but no text or artifact was received."
            )

        print(f"\nResponse from {agent_card.name}:")
        print(answer)

        return {
            "success": True,
            "response": answer
        }


# ============================================================
# WEATHER + GITHUB WORKFLOW
# ============================================================

async def weather_github_workflow(question, discovered_agents):

    if "weather_agent" not in discovered_agents:
        return "Weather Agent is not available."

    if "github_agent" not in discovered_agents:
        return "GitHub Agent is not available."

    city = extract_city(question)

    if not city:
        return (
            "I could not identify the city. "
            "Please mention the city in your question."
        )

    # STEP 1: Get weather
    print("\n================================")
    print("STEP 1: WEATHER AGENT")
    print("================================")

    weather_instruction = (
        f"What is the weather in {city}?"
    )

    weather_result = await contact_agent(
        discovered_agents["weather_agent"],
        weather_instruction
    )

    if not weather_result["success"]:
        return "Weather task failed. GitHub upload was skipped."

    # STEP 2: Upload the saved JSON file to GitHub
    print("\n================================")
    print("STEP 2: GITHUB AGENT")
    print("================================")

    github_instruction = (
        "Upload weather_records.json to GitHub."
    )

    github_result = await contact_agent(
        discovered_agents["github_agent"],
        github_instruction
    )

    if not github_result["success"]:
        return (
            "Weather was retrieved and saved locally, "
            "but the GitHub upload failed."
        )

    # STEP 3: Build a concise final summary
    weather_summary = format_weather_summary(
        weather_result["response"]
    )

    github_summary = format_github_summary(
        github_result["response"]
    )

    return (
        "\nWORKFLOW COMPLETED SUCCESSFULLY\n\n"
        "WEATHER SUMMARY\n"
        f"{weather_summary}\n\n"
        "GITHUB UPLOAD\n"
        f"{github_summary}"
    )


# ============================================================
# MAIN REQUEST PROCESSING
# ============================================================

async def process_question(question):

    discovered_agents = await discover_agents()

    if not discovered_agents:
        return "No agents are currently available."

    # Weather + GitHub workflow
    if (
        is_weather_request(question)
        and is_github_request(question)
    ):

        return await weather_github_workflow(
            question,
            discovered_agents
        )

    # Weather-only request
    if is_weather_request(question):

        if "weather_agent" not in discovered_agents:
            return "Weather Agent is not available."

        result = await contact_agent(
            discovered_agents["weather_agent"],
            question
        )

        return result["response"]

    # GitHub-only request
    if is_github_request(question):

        if "github_agent" not in discovered_agents:
            return "GitHub Agent is not available."

        result = await contact_agent(
            discovered_agents["github_agent"],
            question
        )

        return result["response"]

    return (
        "I could not identify which agent should handle this request. "
        "Currently, the available workflows are Weather and GitHub."
    )


# ============================================================
# MAIN CLI
# ============================================================

async def main():

    print("\n================================")
    print("       MULTI-AGENT AI DEMO")
    print("================================")

    print("\nEnabled agents:")

    for agent_id, config in AGENTS.items():

        status = (
            "Enabled"
            if config["enabled"]
            else "Disabled"
        )

        print(f"{agent_id}: {status}")

    while True:

        question = input(
            "\nAsk something (or type exit): "
        ).strip()

        if question.lower() == "exit":
            print("\nExiting Multi-Agent AI Demo.")
            break

        if not question:
            continue

        try:

            response = await process_question(question)

            print("\n================================")
            print("FINAL RESPONSE")
            print("================================")
            print(response)

        except Exception as error:

            print("\nAn error occurred:")
            print(error)


if __name__ == "__main__":

    asyncio.run(main())
