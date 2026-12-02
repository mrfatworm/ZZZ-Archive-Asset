#!/usr/bin/env python3
"""Push the redeem codes a commit added to the ZZZ Archive app, through Firebase Cloud Messaging.

Runs in .github/workflows/Purge jsDelivr.yml after the purge, so a user who taps the notification
already gets the fresh list. Sends one message per app language to the topic the app subscribes
to (see RedeemNotificationUseCase.topicFor in the app): redeem_codes_<lang>, with a "_dev" suffix
for pushes to the dev branch.

Environment: BEFORE / AFTER (commit range), BRANCH, FIREBASE_SERVICE_ACCOUNT (service account
JSON). DRY_RUN=1 prints the messages instead of sending them.
"""

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

PATH = "Api/RedeemCodes.json"
# How long to wait for jsDelivr to serve the new list before announcing anyway.
CDN_WAIT_SECONDS = 20 * 60
# App language code -> notification title. Keep the codes in sync with the app's Language enum.
TITLES = {
    "en": "New redeem codes",
    "zh": "新的兌換碼",
    "zh-cn": "新的兑换码",
    "ja": "新しい引き換えコード",
}


def codes_at(commit):
    try:
        raw = subprocess.run(
            ["git", "show", f"{commit}:{PATH}"], check=True, capture_output=True, text=True
        ).stdout
    except subprocess.CalledProcessError:
        return []  # The file did not exist yet.
    return json.loads(raw).get("redeem_codes", [])


def is_expired(entry, now):
    expires_at = entry.get("expires_at")
    if not expires_at:
        return False
    try:
        return datetime.fromisoformat(expires_at.replace("Z", "+00:00")) <= now
    except ValueError:
        return False


def new_codes(before, after):
    known = {entry.get("code") for entry in codes_at(before)}
    now = datetime.now(timezone.utc)
    return [
        entry["code"]
        for entry in codes_at(after)
        if entry.get("code") not in known and not is_expired(entry, now)
    ]


def wait_for_cdn(repository, branch, codes):
    """
    Hold the push until jsDelivr serves a list containing every new code, re-purging as needed.

    jsDelivr throttles purging the same file again within ~15 minutes (the purge job then only
    warns), so adding codes one by one would otherwise announce a code the app cannot show yet.
    """
    import requests

    url = f"https://cdn.jsdelivr.net/gh/{repository}@{branch}/{PATH}"
    purge_url = f"https://purge.jsdelivr.net/gh/{repository}@{branch}/{PATH}"
    deadline = time.time() + CDN_WAIT_SECONDS
    while True:
        try:
            served = {e.get("code") for e in requests.get(url, timeout=30).json().get("redeem_codes", [])}
        except (requests.RequestException, ValueError):
            served = set()
        if set(codes) <= served:
            print("jsDelivr serves the new codes.")
            return True
        remaining = deadline - time.time()
        if remaining <= 0:
            return False
        wait = 30
        try:
            result = requests.get(purge_url, timeout=30).json()
            state = next(iter(result.get("paths", {}).values()), {})
            if state.get("throttled"):
                wait = state.get("throttlingReset", wait) + 5
                print(f"Purge throttled; retrying in {wait}s.")
            else:
                print("Purged; checking again.")
        except (requests.RequestException, ValueError) as e:
            print(f"Purge request failed ({e}); retrying in {wait}s.")
        time.sleep(min(wait, max(remaining, 1)))


def access_token(service_account):
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account as sa

    credentials = sa.Credentials.from_service_account_info(
        service_account, scopes=["https://www.googleapis.com/auth/firebase.messaging"]
    )
    credentials.refresh(Request())
    return credentials.token


def message(topic, title, body):
    return {
        "message": {
            "topic": topic,
            "notification": {"title": title, "body": body},
            # Read by the app when the notification is tapped: open the redeem-code tab.
            "data": {"screen": "redeem_codes"},
            "android": {"notification": {"channel_id": "redeem_codes"}},
            "apns": {"payload": {"aps": {"sound": "default"}}},
        }
    }


def main():
    before, after, branch = os.environ["BEFORE"], os.environ["AFTER"], os.environ["BRANCH"]
    if not before or set(before) == {"0"}:
        print("No previous commit (new branch or manual run); not announcing the whole list.")
        return 0
    codes = new_codes(before, after)
    if not codes:
        print("No new, unexpired redeem codes in this push.")
        return 0

    suffix = "" if branch == "main" else "_dev"
    body = " · ".join(codes)
    messages = [message(f"redeem_codes_{lang}{suffix}", title, body) for lang, title in TITLES.items()]

    if os.environ.get("DRY_RUN") == "1":
        print(json.dumps(messages, ensure_ascii=False, indent=2))
        return 0

    raw_account = os.environ.get("FIREBASE_SERVICE_ACCOUNT", "")
    if not raw_account:
        print("::warning::FIREBASE_SERVICE_ACCOUNT is not set; skipping the push.")
        return 0
    service_account = json.loads(raw_account)

    import requests

    if not wait_for_cdn(os.environ["GITHUB_REPOSITORY"], branch, codes):
        print(f"::warning::jsDelivr still serves the old list after {CDN_WAIT_SECONDS}s; announcing anyway.")

    token = access_token(service_account)
    url = f"https://fcm.googleapis.com/v1/projects/{service_account['project_id']}/messages:send"
    failed = False
    for payload in messages:
        response = requests.post(url, json=payload, headers={"Authorization": f"Bearer {token}"}, timeout=30)
        topic = payload["message"]["topic"]
        if response.ok:
            print(f"sent to {topic}: {body}")
        else:
            print(f"::error::sending to {topic} failed: {response.status_code} {response.text}")
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
