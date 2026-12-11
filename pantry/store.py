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
    Nothing available (absent or tracked item) always refuses, however
    small the quantity.
    """
    item = items.get(name)
    available = item["qty"] if item else 0
    if available == 0 or qty > available + EPSILON:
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


def set_minimum(items, name, qty):
    """Set an item's minimum, creating a tracked item when absent; zero clears.

    Returns True when the pantry changed. Clearing a tracked item forgets
    it completely; clearing an absent or minimum-free item changes nothing.
    """
    item = items.get(name)
    if qty > 0:
        if item is None:
            item = {"qty": 0.0, "unit": None, "expires": None}
            items[name] = item
        item["min"] = qty
        return True
    if item is None:
        return False
    if is_tracked(item):
        del items[name]
        return True
    if item.get("min") is None:
        return False
    del item["min"]
    return True


def below_minimum(items):
    """Items strictly below their minimum, alphabetically: (name, item, needed)."""
    rows = []
    for name in sorted(items):
        item = items[name]
        minimum = item.get("min")
        if minimum is None:
            continue
        qty = item.get("qty", 0)
        if qty < minimum:
            rows.append((name, item, minimum - qty))
    return rows


def expiring(items, days):
    """Items expiring today through today+days, soonest first.

    Returns (name, item, days_left) sorted by expiry then name. Tracked
    and dateless items never appear.
    """
    start = today()
    rows = []
    for name, item in items.items():
        if is_tracked(item) or not item.get("expires"):
            continue
        days_left = (datetime.date.fromisoformat(item["expires"]) - start).days
        if 0 <= days_left <= days:
            rows.append((name, item, days_left))
    rows.sort(key=lambda row: (row[1]["expires"], row[0]))
    return rows


def add(items, name, qty, unit=None, expires=None):
    """Add qty of an item. An existing item keeps its unit and date unless new ones are given.

    A tracked item instead takes its unit and date fresh from this call,
    keeping only its minimum.
    """
    item = items.get(name, {"qty": 0.0, "unit": None, "expires": None})
    tracked = is_tracked(item)
    item["qty"] = item["qty"] + qty
    if tracked:
        item["unit"] = unit
        item["expires"] = expires
    else:
        if unit:
            item["unit"] = unit
        if expires:
            item["expires"] = expires
    items[name] = item
    return item
