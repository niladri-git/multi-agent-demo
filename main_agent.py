import asyncio

from a2a.client import create_client
from a2a.helpers import get_message_text, new_text_message
from a2a.types import Role, SendMessageRequest


WEATHER_AGENT_URL = "http://127.0.0.1:9999/"


async def main():

    # 1. Connect to the Weather A2A Agent
    print("Connecting to Weather Agent...")

    async with await create_client(WEATHER_AGENT_URL) as client:

        # 2. Create a user message
        message = new_text_message(
            "Get current weather in Bengaluru and convert it to Fahrenheit.",
            role=Role.ROLE_USER,
        )

        request = SendMessageRequest(message=message)

        # 3. Send the message using A2A
        print("Sending request through A2A...")

        # 4. Receive the response
        async for chunk in client.send_message(request):

            if chunk.HasField("message"):
                answer = get_message_text(chunk.message)
                print("\nFinal response from Weather Agent:")
                print(answer)


if __name__ == "__main__":
    asyncio.run(main())