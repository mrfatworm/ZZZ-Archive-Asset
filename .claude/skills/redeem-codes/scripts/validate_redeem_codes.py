#!/usr/bin/env python3
"""Validate Api/RedeemCodes.json against what the ZZZ Archive app accepts.

Usage: python3 -I .claude/skills/redeem-codes/scripts/validate_redeem_codes.py [path]

Exits 1 when the file has an error the app would trip over: the app drops a bad entry
silently, so an error here means a code users would never see. Warnings are printed but do
not fail the run.
"""

import json
import re
import sys
from datetime import datetime, timedelta, timezone

# Keep in sync with RedeemRewardItem in the app (feature/redeem/model/RedeemCode.kt). An id the
# app does not know is dropped from the card, so it is reported as an error here.
KNOWN_REWARD_IDS = {
    "polychrome",
    "dennies",
    "official_investigator_log",
    "senior_investigator_log",
    "w_engine_power_supply",
    "w_engine_energy_module",
    "bangboo_algorithm_module",
}
# ServersList names in the app, lower case.
KNOWN_SERVERS = {"asia", "america", "europe", "tw_hk_mo"}
KNOWN_TYPES = {"permanent", "limited"}
KNOWN_KEYS = {"code", "type", "rewards", "servers", "expires_at", "added_at"}
CODE_PATTERN = re.compile(r"^[A-Z0-9]{4,32}$")
STALE_AFTER = timedelta(days=7)


def parse_time(value):
    """ISO 8601 with an explicit offset; a time without one is ambiguous across servers."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "Api/RedeemCodes.json"
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"ERROR {path}: {e}")
        return 1

    errors, warnings, notes = [], [], []
    entries = data.get("redeem_codes") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        print('ERROR top level must be {"redeem_codes": [...]}')
        return 1

    now = datetime.now(timezone.utc)
    seen = set()
    for index, entry in enumerate(entries):
        label = f"#{index}"
        if not isinstance(entry, dict):
            errors.append(f"{label}: entry must be an object")
            continue
        code = entry.get("code")
        label = f"#{index} {code}"
        if not isinstance(code, str) or not CODE_PATTERN.match(code):
            errors.append(f"{label}: code must be 4-32 upper-case letters or digits")
        elif code in seen:
            errors.append(f"{label}: duplicate code")
        seen.add(code)

        for key in entry.keys() - KNOWN_KEYS:
            warnings.append(f"{label}: unknown key '{key}' (the app ignores it)")

        entry_type = entry.get("type", "permanent")
        if entry_type not in KNOWN_TYPES:
            errors.append(f"{label}: type must be one of {sorted(KNOWN_TYPES)}")

        rewards = entry.get("rewards", [])
        if not isinstance(rewards, list):
            errors.append(f"{label}: rewards must be a list")
            rewards = []
        for reward in rewards:
            if not isinstance(reward, dict):
                errors.append(f"{label}: each reward must be an object")
                continue
            if reward.get("id") not in KNOWN_REWARD_IDS:
                errors.append(
                    f"{label}: unknown reward id '{reward.get('id')}', known: {sorted(KNOWN_REWARD_IDS)}"
                )
            count = reward.get("count")
            if not isinstance(count, int) or isinstance(count, bool) or count <= 0:
                errors.append(f"{label}: reward count must be a positive integer")

        servers = entry.get("servers", [])
        if not isinstance(servers, list) or any(s not in KNOWN_SERVERS for s in servers):
            errors.append(f"{label}: servers must be a list drawn from {sorted(KNOWN_SERVERS)}")

        if parse_time(entry.get("added_at")) is None:
            errors.append(f"{label}: added_at is required, ISO 8601 with an offset")

        if "expires_at" in entry and entry["expires_at"] is not None:
            expires_at = parse_time(entry["expires_at"])
            if expires_at is None:
                errors.append(f"{label}: expires_at must be ISO 8601 with an offset, e.g. 2026-12-02T23:59:00+08:00")
            else:
                if entry_type == "permanent":
                    warnings.append(f"{label}: has expires_at but type is permanent (the app shows it as limited)")
                if expires_at < now - STALE_AFTER:
                    notes.append(f"{label}: expired over {STALE_AFTER.days} days ago, safe to remove")
                elif expires_at < now:
                    notes.append(f"{label}: expired (the app already hides it)")

    for line in errors:
        print(f"ERROR {line}")
    for line in warnings:
        print(f"WARN  {line}")
    for line in notes:
        print(f"NOTE  {line}")
    print(f"{len(entries)} entr{'y' if len(entries) == 1 else 'ies'}, {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
