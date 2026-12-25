"""Reads and writes the pantry file: a JSON object of {name: {qty, unit, expires, min?}}.
`min` is the item's optional minimum; absence means no minimum."""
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


def use(items, name, qty):
    """Subtract qty from the item's quantity. An item whose quantity reaches
    zero is dropped from the pantry, unless it has a minimum: then it stays
    stored as a used-up item (quantity zero, minimum kept) and only leaves
    the pantry list. Raises ValueError for an unknown item or a qty above
    the current quantity, before anything changes."""
    if name not in items:
        raise ValueError("unknown item: %s" % name)
    item = items[name]
    if qty > item["qty"]:
        raise ValueError("cannot use %g of %s: have %g" % (qty, name, item["qty"]))
    item["qty"] = item["qty"] - qty
    if item["qty"] <= 0 and item.get("min") is None:
        del items[name]
    return item


def set_min(items, name, qty):
    """Set the item's minimum to qty. A missing item is created at quantity
    zero. The minimum uses the item's unit; there is no unit conversion."""
    if name not in items:
        items[name] = {"qty": 0.0, "unit": None, "expires": None, "min": qty}
    else:
        items[name]["min"] = qty
    return items[name]


def clear_min(items, name):
    """Clear the item's minimum. The item is dropped if its quantity is also
    zero; an item with quantity above zero stays with no minimum."""
    if name in items:
        items[name].pop("min", None)
        if items[name]["qty"] <= 0:
            del items[name]


def below_minimum(items):
    """The items whose quantity is below their minimum, sorted by name,
    each with its need (minimum minus quantity)."""
    rows = []
    for name in sorted(items):
        item = items[name]
        minimum = item.get("min")
        if minimum is not None and item["qty"] < minimum:
            rows.append((name, item, minimum - item["qty"]))
    return rows


def expiring(items, days):
    """The items with quantity above zero whose expiry date is from today
    through today + days inclusive, sorted by expiry date then name."""
    today_date = today()
    today_text = today_date.isoformat()
    limit = (today_date + datetime.timedelta(days=days)).isoformat()
    rows = []
    for name in sorted(items):
        item = items[name]
        expires = item.get("expires")
        if item["qty"] <= 0 or not expires:
            continue
        if today_text <= expires <= limit:
            rows.append((name, item))
    rows.sort(key=lambda row: (row[1]["expires"], row[0]))
    return rows
