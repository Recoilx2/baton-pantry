"""Reads and writes the pantry file: {name: {qty, unit, expires, min?}}; absent min means none."""
import datetime
import json
import os


def default_path():
    return os.environ.get("PANTRY_FILE") or os.path.join(os.path.expanduser("~"), ".pantry.json")


def today():
    """Today's date; PANTRY_TODAY (YYYY-MM-DD) overrides it."""
    override = os.environ.get("PANTRY_TODAY")
    if override:
        return datetime.date.fromisoformat(override)
    return datetime.date.today()


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(path, items):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, sort_keys=True)
    os.replace(tmp, path)


EPSILON = 1e-9


class Refusal(Exception):
    """A use that cannot be honoured; the pantry must not be saved."""


def is_tracked(item):
    return item.get("qty", 0) == 0 and item.get("min") is not None


def use(items, name, qty):
    """Subtract qty from an item, raising Refusal if there is not enough.

    A remainder within EPSILON of zero (including exceeding stock by at
    most that) counts as used up: a minimum-free item is forgotten, an
    item with a minimum is retained as a tracked item at quantity zero.
    """
    item = items.get(name)
    available = item["qty"] if item else 0
    if qty > available + EPSILON:
        raise Refusal("cannot use %g %s: only %g available" % (qty, name, available))
    remaining = available - qty
    if remaining <= EPSILON:
        if item.get("min") is not None:
            item["qty"] = 0.0
        else:
            del items[name]
    else:
        item["qty"] = remaining
    return item


def add(items, name, qty, unit=None, expires=None):
    """Add qty of an item. An existing item keeps its unit and date unless new ones are given."""
    item = items.get(name, {"qty": 0.0, "unit": None, "expires": None})
    item["qty"] = item["qty"] + qty
    if unit:
        item["unit"] = unit
    if expires:
        item["expires"] = expires
    items[name] = item
    return item
