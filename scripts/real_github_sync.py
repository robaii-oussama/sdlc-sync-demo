import os
import re
import base64
import requests

REPO_FULL = os.environ["GITHUB_REPOSITORY"]
TOKEN = os.environ["GITHUB_TOKEN"]
API = f"https://api.github.com/repos/{REPO_FULL}"

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

# 1. GET latest Git tag (Source of Truth)
tags = requests.get(f"{API}/tags", headers=HEADERS).json()
if not tags:
    print("No tags found.")
    raise SystemExit(0)

latest_tag = tags[0]["name"]
print(f"[SOURCE OF TRUTH] Latest Git tag: {latest_tag}")

# 2. GET README.md content
readme_resp = requests.get(f"{API}/contents/README.md", headers=HEADERS).json()
file_sha = readme_resp["sha"]
readme_text = base64.b64decode(readme_resp["content"]).decode("utf-8")

match = re.search(r"Current Release:\s*(v[\d.]+)", readme_text)
doc_version = match.group(1) if match else "unknown"
print(f"[DOCUMENTATION]   README version: {doc_version}")

# 3. Consistency check
if doc_version == latest_tag:
    print("Everything is in sync! Nothing to do.")
    raise SystemExit(0)

print(f"[MISMATCH DETECTED] {doc_version} != {latest_tag} -> Opening automated PR...")

# 4. GET commit SHA of 'main'
main_sha = requests.get(f"{API}/git/ref/heads/main", headers=HEADERS).json()["object"]["sha"]

# 5. POST create new branch
new_branch = f"auto/sync-doc-{latest_tag}"
res_branch = requests.post(
    f"{API}/git/refs",
    headers=HEADERS,
    json={"ref": f"refs/heads/{new_branch}", "sha": main_sha},
)
if res_branch.status_code == 422:
    print(f"Branch {new_branch} already exists. Skipping.")
    raise SystemExit(0)
res_branch.raise_for_status()

# 6. PUT update README.md on the new branch
updated_text = readme_text.replace(f"Current Release: {doc_version}", f"Current Release: {latest_tag}")
encoded_content = base64.b64encode(updated_text.encode("utf-8")).decode("utf-8")

res_put = requests.put(
    f"{API}/contents/README.md",
    headers=HEADERS,
    json={
        "message": f"docs: sync version {doc_version} -> {latest_tag}",
        "content": encoded_content,
        "sha": file_sha,
        "branch": new_branch,
    },
)
res_put.raise_for_status()

# 7. POST open Pull Request
res_pr = requests.post(
    f"{API}/pulls",
    headers=HEADERS,
    json={
        "title": f"docs: update release version to {latest_tag}",
        "head": new_branch,
        "base": "main",
        "body": (
            f"Automated SDLC consistency check detected a version mismatch:\n"
            f"- **Documented in README:** `{doc_version}`\n"
            f"- **Latest Git Tag:** `{latest_tag}`\n\n"
            f"Please review and merge."
        ),
    },
)
res_pr.raise_for_status()
print(f"[SUCCESS] Pull Request opened: {res_pr.json()['html_url']}")