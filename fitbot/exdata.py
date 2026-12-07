"""Loads exercises.json (shared with the web app)."""
import json
import os

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exercises.json")
_DATA = None


def data():
    global _DATA
    if _DATA is None:
        with open(_PATH, encoding="utf-8") as f:
            _DATA = json.load(f)
    return _DATA


def groups():
    return data()["groups"]


def by_id(eid):
    for e in data()["exercises"]:
        if e["id"] == eid:
            return e
    return None


def in_group(gid):
    return [e for e in data()["exercises"] if e["group"] == gid]


def split_for(days):
    days = min(5, max(3, int(days or 4)))
    return data()["splits"][str(days)]
