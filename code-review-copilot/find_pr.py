"""Create a test PR on hybrid-engine repo via GitHub API."""
import sys
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import requests
import config
import base64

TOKEN = config.GITHUB_TOKEN
REPO = "akbarbashashaik2006-cmd/hybrid-engine"
BRANCH = "test-review-bot"
BASE = "main"

headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
}

# Step 1: Get the SHA of the main branch
r = requests.get(f"https://api.github.com/repos/{REPO}/git/ref/heads/{BASE}", headers=headers)
main_sha = r.json()["object"]["sha"]
print(f"1. Main branch SHA: {main_sha}")

# Step 2: Create a new branch
r = requests.post(
    f"https://api.github.com/repos/{REPO}/git/refs",
    headers=headers,
    json={"ref": f"refs/heads/{BRANCH}", "sha": main_sha},
)
if r.status_code == 201:
    print(f"2. Created branch: {BRANCH}")
elif r.status_code == 422:
    print(f"2. Branch {BRANCH} already exists, continuing...")
else:
    print(f"2. Branch creation: {r.status_code} {r.text}")

# Step 3: Add a Python file with some intentional issues for the reviewer to find
test_code = '''import os
import pickle

def get_user_data(user_input):
    query = "SELECT * FROM users WHERE name = '" + user_input + "'"
    data = eval(user_input)
    password = "admin123"
    f = open("/tmp/data.txt")
    result = f.read()
    return result

def divide(a, b):
    return a / b

def process_list(items):
    for i in range(0, len(items)):
        print(items[i])
'''

content_b64 = base64.b64encode(test_code.encode()).decode()

r = requests.put(
    f"https://api.github.com/repos/{REPO}/contents/test_example.py",
    headers=headers,
    json={
        "message": "Add test_example.py with sample code for review",
        "content": content_b64,
        "branch": BRANCH,
    },
)
if r.status_code in (200, 201):
    print("3. Added test_example.py to branch")
else:
    print(f"3. File creation: {r.status_code} {r.text}")

# Step 4: Create the Pull Request
r = requests.post(
    f"https://api.github.com/repos/{REPO}/pulls",
    headers=headers,
    json={
        "title": "Add test_example.py for code review demo",
        "body": "This PR adds a test Python file to demo the Code Review Copilot.",
        "head": BRANCH,
        "base": BASE,
    },
)
if r.status_code == 201:
    pr = r.json()
    print(f"\n=== PR CREATED SUCCESSFULLY ===")
    print(f"PR URL: https://github.com/{REPO}/pull/{pr['number']}")
    print(f"\nNow run:")
    print(f"  python review_pr.py https://github.com/{REPO}/pull/{pr['number']}")
else:
    print(f"4. PR creation: {r.status_code} {r.text}")
