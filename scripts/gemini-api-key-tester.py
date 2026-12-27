
import os
import sys
import time

from google import genai
from google.genai import types

# --------------------------------------------------
# RUNNING INSTRUCTIONS
# --------------------------------------------------
#
# $env:GEMINI_API_KEY = 'YOUR_API_KEY'
# echo $env:GEMINI_API_KEY
#
# python .\\gemini-api-key-tester.py
#
# --------------------------------------------------


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

MODEL_NAME = "gemini-3.5-flash-lite"
API_KEY_ENV = "GEMINI_API_KEY"
TIMEOUT_MS = 120_000

TEST_PROMPT = "Reply with: Gemini API connection successful."


# --------------------------------------------------
# PROGRESS REPORTING
# --------------------------------------------------

def progress(message):
    print(f"[INFO] {message}", flush=True)


def success(message):
    print(f"[SUCCESS] {message}", flush=True)


def warning(message):
    print(f"[WARNING] {message}", flush=True)


def failure(message):
    print(f"[ERROR] {message}", flush=True)


# --------------------------------------------------
# CHECK ENVIRONMENT VARIABLE
# --------------------------------------------------

def get_api_key():

    progress("Checking environment variables...")

    api_key = os.getenv(API_KEY_ENV)

    if api_key is None:
        failure(
            f"{API_KEY_ENV} is not set."
        )
        print(
            "\nSet it in PowerShell using:\n"
            '$env:GEMINI_API_KEY="YOUR_API_KEY"'
        )
        return None

    if not api_key.strip():
        failure(
            f"{API_KEY_ENV} is set but empty."
        )
        return None

    success(
        f"{API_KEY_ENV} is configured."
    )

    # Never print the actual API key.
    return api_key.strip()


# --------------------------------------------------
# CLASSIFY API ERRORS
# --------------------------------------------------

def handle_error(error):

    error_message = str(error)
    error_lower = error_message.lower()

    failure("Gemini API request failed.")

    if "401" in error_message or "unauthorized" in error_lower:
        print("Reason: API key is invalid or unauthorized.")
        print("Action: Verify your Gemini API key.")

    elif "403" in error_message or "permission" in error_lower:
        print("Reason: Access to the requested API or model is forbidden.")
        print("Action: Check API access, project settings and permissions.")

    elif "404" in error_message or "not_found" in error_lower:
        print("Reason: The requested model or endpoint was not found.")
        print(f"Action: Verify that {MODEL_NAME} is currently supported.")

    elif "429" in error_message or "resource_exhausted" in error_lower:
        print("Reason: API quota or rate limit exceeded.")
        print("Action: Check your Gemini API quota and billing settings.")

    elif (
        "timeout" in error_lower
        or "timed out" in error_lower
        or "deadline" in error_lower
    ):
        print("Reason: Gemini did not respond before the timeout.")
        print("Action: Check network connectivity and try again later.")

    elif (
        "connection" in error_lower
        or "network" in error_lower
        or "dns" in error_lower
    ):
        print("Reason: Network connection problem.")
        print("Action: Check internet connectivity, DNS and proxy settings.")

    else:
        print("Reason: Unexpected API or SDK error.")
        print("Details:", error_message)


# --------------------------------------------------
# TEST GEMINI API
# --------------------------------------------------

def test_gemini_api(api_key):

    client = None

    try:

        # Step 1: Initialize client
        progress("Initializing Gemini client...")

        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=TIMEOUT_MS
            )
        )

        success("Gemini client initialized.")

        # Step 2: Send test request
        progress(
            f"Sending test request to model: {MODEL_NAME}"
        )

        start_time = time.perf_counter()

        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=TEST_PROMPT,
        )

        elapsed = time.perf_counter() - start_time

        # Step 3: Validate response
        progress("Validating Gemini response...")

        if not response or not response.text:
            warning("Gemini returned an empty response.")
            return False

        # Step 4: Display result
        success("Gemini API request completed.")

        print("\n===================================")
        print("          GEMINI RESPONSE")
        print("===================================")

        print(response.text)

        print("\n===================================")
        print(f"Model: {MODEL_NAME}")
        print(f"Response time: {elapsed:.2f} seconds")
        print("Status: SUCCESS")
        print("===================================")

        return True

    except Exception as error:

        handle_error(error)
        return False

    finally:

        if client is not None:
            try:
                client.close()
                progress("Gemini client closed.")
            except Exception:
                warning("Could not explicitly close the client.")


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    print("\n===================================")
    print("       GEMINI API KEY TESTER")
    print("===================================\n")

    # Step 1: Check API key
    api_key = get_api_key()

    if not api_key:
        sys.exit(1)

    # Step 2: Test API
    result = test_gemini_api(api_key)

    if result:
        success("All checks passed.")
        sys.exit(0)

    failure("Gemini API test failed.")
    sys.exit(1)


if __name__ == "__main__":
    main()
