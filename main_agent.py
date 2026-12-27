
import asyncio
import uuid
import httpx

from a2a.client import (
    A2ACardResolver,
    create_client,
    ClientConfig,
)

from a2a.types import (
    Message,
    Part,
    Role,
    SendMessageRequest,
)


# --------------------------------------------------
# 1. AGENT CONFIGURATION
# --------------------------------------------------

AGENTS = {
    "weather_agent": "http://127.0.0.1:9999",
    "math_agent": "http://127.0.0.1:9998",
}


# --------------------------------------------------
# 2. HELPER FUNCTIONS
# --------------------------------------------------

def get_message_text(message):
    """Extract text from an A2A message."""

    if not message:
        return ""

    result = []

    for part in message.parts:
        if hasattr(part, "text") and part.text:
            result.append(part.text)

    return "\n".join(result)


def get_artifact_text(artifact):
    """Extract text from an A2A artifact."""

    if not artifact:
        return ""

    result = []

    for part in artifact.parts:
        if hasattr(part, "text") and part.text:
            result.append(part.text)

    return "\n".join(result)


# --------------------------------------------------
# 3. DISCOVER AGENTS USING AGENT CARDS
# --------------------------------------------------

async def discover_agents():

    discovered_agents = {}

    print("\nDiscovering available agents...")

    async with httpx.AsyncClient(timeout=15.0) as http_client:

        for agent_id, base_url in AGENTS.items():

            try:
                print(f"\nDiscovering {agent_id}...")

                resolver = A2ACardResolver(
                    httpx_client=http_client,
                    base_url=base_url,
                )

                card = await resolver.get_agent_card()

                print(f"Discovered: {card.name}")
                print(f"Description: {card.description}")

                for skill in card.skills:
                    print(f"Skill: {skill.name}")

                discovered_agents[agent_id] = {
                    "card": card,
                    "name": card.name,
                    "description": card.description,
                    "skills": card.skills,
                }

            except Exception as error:
                print(
                    f"Could not discover {agent_id}: {error}"
                )

    return discovered_agents


# --------------------------------------------------
# 4. RULE-BASED AGENT SELECTION
# --------------------------------------------------

def choose_agent(question, discovered_agents):

    question_lower = question.lower()

    # Weather-related questions
    if (
        "weather" in question_lower
        or "temperature in" in question_lower
        or "forecast" in question_lower
    ):

        if "weather_agent" in discovered_agents:
            return "weather_agent"

    # Math and temperature-conversion questions
    if (
        "convert" in question_lower
        or "celsius" in question_lower
        or "fahrenheit" in question_lower
        or "temperature conversion" in question_lower
    ):

        if "math_agent" in discovered_agents:
            return "math_agent"

    return None


# --------------------------------------------------
# 5. CONTACT SELECTED AGENT USING A2A
# --------------------------------------------------

async def contact_agent(agent_card, instruction):

    # Increase HTTP timeout to 60 seconds.
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(
            60.0,
            connect=10.0,
        )
    ) as http_client:

        client_config = ClientConfig(
            httpx_client=http_client
        )

        client = await create_client(
            agent_card,
            client_config=client_config,
        )

        try:

            # Create the user's A2A message
            message = Message(
                role=Role.ROLE_USER,
                message_id=str(uuid.uuid4()),
                context_id=str(uuid.uuid4()),
                parts=[
                    Part(text=instruction)
                ],
            )

            request = SendMessageRequest(
                message=message
            )

            answer = None

            print("\nSending request to A2A Agent...")

            # Receive the agent's response
            async for chunk in client.send_message(request):

                # Case 1: Direct message response
                if chunk.HasField("message"):

                    answer = get_message_text(
                        chunk.message
                    )

                # Case 2: Artifact response
                elif chunk.HasField("artifact_update"):

                    answer = get_artifact_text(
                        chunk.artifact_update.artifact
                    )

                # Case 3: Task response
                elif chunk.HasField("task"):

                    task = chunk.task

                    if task.artifacts:

                        answer = get_artifact_text(
                            task.artifacts[-1]
                        )

                # Case 4: Status update
                elif chunk.HasField("status_update"):

                    status = chunk.status_update.status

                    if status.message:

                        print(
                            "Agent status:",
                            get_message_text(
                                status.message
                            )
                        )

            if not answer:

                raise RuntimeError(
                    "Agent returned no answer."
                )

            return answer

        finally:

            await client.close()


# --------------------------------------------------
# 6. PROCESS USER QUESTION
# --------------------------------------------------

async def process_question(question):

    # Step 1: Discover available agents
    discovered_agents = await discover_agents()

    if not discovered_agents:

        return "No agents are currently available."

    # Step 2: Select the appropriate agent
    selected_agent_id = choose_agent(
        question,
        discovered_agents,
    )

    if not selected_agent_id:

        return (
            "Sorry, I could not identify a suitable agent "
            "for your question."
        )

    selected_agent = discovered_agents[
        selected_agent_id
    ]

    print(
        f"\nSelected Agent: {selected_agent['name']}"
    )

    print(
        f"Instruction: {question}"
    )

    # Step 3: Contact the selected agent
    try:

        response = await contact_agent(
            selected_agent["card"],
            question,
        )

        return response

    except Exception as error:

        return f"Error communicating with agent: {error}"


# --------------------------------------------------
# 7. MAIN USER INTERFACE
# --------------------------------------------------

async def main():

    print("\n================================")
    print("       MULTI-AGENT AI DEMO")
    print("        Rule-Based Routing")
    print("================================")

    while True:

        question = input(
            "\nAsk something (or type exit): "
        )

        if question.lower().strip() == "exit":

            print("\nExiting Multi-Agent Demo...")
            break

        if not question.strip():

            continue

        response = await process_question(
            question
        )

        print("\n================================")
        print("             RESPONSE")
        print("================================")

        print(response)


# --------------------------------------------------
# 8. APPLICATION ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":

    asyncio.run(main())
