import os
import requests
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

GITHUB_OWNER = os.getenv("GITHUB_OWNER")
GITHUB_REPO = os.getenv("GITHUB_REPO")
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main")
GITHUB_TOKEN = os.getenv("GITHUB_PERSONAL_ACCESS_TOKEN")

BASE_URL = "https://api.github.com"

print("\n===================================")
print("     GITHUB TOKEN VERIFICATION")
print("===================================")

# Check configuration
if not all([GITHUB_OWNER, GITHUB_REPO, GITHUB_TOKEN]):
    print("ERROR: Missing configuration in .env")
    raise SystemExit(1)

headers = {
    "Authorization": f"Bearer {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "multi-agent-demo"
}

# Test 1: Validate token
print("\nTest 1: Validating token...")

try:
    response = requests.get(
        f"{BASE_URL}/user",
        headers=headers,
        timeout=15
    )

    response.raise_for_status()
    user = response.json()

    print("SUCCESS: Token is valid.")
    print(f"Authenticated user: {user['login']}")

except requests.exceptions.RequestException as error:
    print("FAILED: Token validation failed.")
    print(f"Details: {error}")
    raise SystemExit(1)


# Test 2: Check repository access
print("\nTest 2: Checking repository access...")

repo_url = (
    f"{BASE_URL}/repos/{GITHUB_OWNER}/{GITHUB_REPO}"
)

try:
    response = requests.get(
        repo_url,
        headers=headers,
        timeout=15
    )

    response.raise_for_status()
    repo = response.json()

    print("SUCCESS: Repository is accessible.")
    print(f"Repository: {repo['full_name']}")
    print(f"Default branch: {repo['default_branch']}")

except requests.exceptions.RequestException as error:
    print("FAILED: Repository access failed.")
    print(f"Details: {error}")
    raise SystemExit(1)


# Test 3: Check write permission
print("\nTest 3: Checking repository permissions...")

permissions = repo.get("permissions")

if permissions is not None:
    can_read = permissions.get("pull", False)
    can_write = permissions.get("push", False)

    print(f"Read permission : {can_read}")
    print(f"Write permission: {can_write}")

    if can_write:
        print("SUCCESS: Write permission confirmed.")
    else:
        print("WARNING: Write permission not confirmed.")

else:
    print("Repository permissions were not returned.")
    print("Write access could not be confirmed.")


print("\n===================================")
print("       VERIFICATION COMPLETE")
print("===================================")
