"""Reads and writes the pantry file: {name: {qty, unit, expires, min?}}; absent min means none."""
import dataclasses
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


@dataclasses.dataclass
class _Item:
    qty: float
    unit: str | None = None
    expires: datetime.date | None = None
    minimum: float | None = None


def _is_tracked(item):
    return item.qty == 0 and item.minimum is not None


def _load_records(path):
    records = {}
    for name, data in load(path).items():
        expires = data.get("expires")
        records[name] = _Item(
            qty=data["qty"],
            unit=data.get("unit"),
            expires=datetime.date.fromisoformat(expires) if expires else None,
            minimum=data.get("min"),
        )
    return records


def _save_records(path, records):
    items = {}
    for name, item in records.items():
        data = {
            "qty": item.qty,
            "unit": item.unit,
            "expires": item.expires.isoformat() if item.expires else None,
        }
        if item.minimum is not None:
            data["min"] = item.minimum
        items[name] = data
    save(path, items)


def add(path, name, qty, unit=None, expires=None):
    """Add qty of an item and return the confirmation line.

    An existing item keeps its unit and date unless new ones are given.
    A tracked item instead takes its unit and date fresh from this call,
    keeping only its minimum.
    """
    items = _load_records(path)
    item = items.get(name)
    if item is None:
        item = _Item(qty=0.0)
        items[name] = item
    tracked = _is_tracked(item)
    item.qty = item.qty + qty
    if tracked:
        item.unit = unit
        item.expires = expires
    else:
        if unit:
            item.unit = unit
        if expires:
            item.expires = expires
    _save_records(path, items)
    return "added %g %s\n" % (qty, name)


def use(path, name, qty):
    """Subtract qty from an item and return the confirmation line.

    A remainder within EPSILON of zero (including exceeding stock by at
    most that) counts as used up: a minimum-free item is forgotten, an
    item with a minimum is retained as a tracked item at quantity zero.
    Nothing available (absent or tracked item) always refuses, however
    small the quantity, and nothing is saved.
    """
    items = _load_records(path)
    item = items.get(name)
    available = item.qty if item else 0
    if available == 0 or qty > available + EPSILON:
        raise Refusal("cannot use %g %s: only %g available" % (qty, name, available))
    remaining = available - qty
    if remaining <= EPSILON:
        if item.minimum is not None:
            item.qty = 0.0
        else:
            del items[name]
    else:
        item.qty = remaining
    _save_records(path, items)
    return "used %g %s\n" % (qty, name)


def set_minimum(path, name, qty):
    """Set an item's minimum, creating a tracked item when absent; zero clears.

    Clearing a tracked item forgets it completely; clearing an absent or
    minimum-free item changes nothing and saves nothing, though the
    no-op announcement is returned in every clearing case.
    """
    items = _load_records(path)
    item = items.get(name)
    if qty > 0:
        if item is None:
            item = _Item(qty=0.0)
            items[name] = item
        item.minimum = qty
        _save_records(path, items)
        return "minimum %g %s\n" % (qty, name)
    cleared = "minimum cleared for %s\n" % name
    if item is None:
        return cleared
    if _is_tracked(item):
        del items[name]
        _save_records(path, items)
        return cleared
    if item.minimum is None:
        return cleared
    item.minimum = None
    _save_records(path, items)
    return cleared


def shopping(path, as_json=False):
    """Return the finished shopping text for items below their minimum.

    Tracked items are included when below their minimum; needed is the
    minimum minus the current quantity. A read: never saves.
    """
    items = _load_records(path)
    rows = []
    for name in sorted(items):
        item = items[name]
        if item.minimum is None:
            continue
        if item.qty < item.minimum:
            rows.append((name, item, item.minimum - item.qty))
    if as_json:
        return (
            json.dumps(
                [
                    {
                        "name": name,
                        "qty": item.qty,
                        "unit": item.unit,
                        "min": item.minimum,
                        "needed": needed,
                    }
                    for name, item, needed in rows
                ]
            )
            + "\n"
        )
    if not rows:
        return "Nothing to buy.\n"
    lines = []
    for name, item, needed in rows:
        unit = " " + item.unit if item.unit else ""
        lines.append(
            "%s  %g%s  min %g%s  need %g%s\n"
            % (name, item.qty, unit, item.minimum, unit, needed, unit)
        )
    return "".join(lines)


def expiring(path, today, days, as_json=False):
    """Return the finished expiring text for today through today+days.

    Soonest first, with days_left (whole days from today to expiry)
    judged once against the supplied today. Tracked and dateless
    items never appear. A read: never saves.
    """
    items = _load_records(path)
    rows = []
    for name, item in items.items():
        if _is_tracked(item) or item.expires is None:
            continue
        days_left = (item.expires - today).days
        if 0 <= days_left <= days:
            rows.append((name, item, days_left))
    rows.sort(key=lambda row: (row[1].expires, row[0]))
    if as_json:
        return (
            json.dumps(
                [
                    {
                        "name": name,
                        "qty": item.qty,
                        "unit": item.unit,
                        "expires": item.expires.isoformat(),
                        "days_left": days_left,
                    }
                    for name, item, days_left in rows
                ]
            )
            + "\n"
        )
    if not rows:
        return "Nothing expiring.\n"
    lines = []
    for name, item, _days_left in rows:
        line = "%s  %g" % (name, item.qty)
        if item.unit:
            line += " " + item.unit
        if item.expires:
            line += "  expires " + item.expires.isoformat()
            if item.expires < today:
                line += " (expired)"
        lines.append(line + "\n")
    return "".join(lines)


def list_view(path, today, as_json=False):
    """Return the finished list text, judging expiry against today."""
    items = _load_records(path)
    shown = [name for name in sorted(items) if not _is_tracked(items[name])]
    if as_json:
        rows = [
            {
                "name": name,
                "qty": items[name].qty,
                "unit": items[name].unit,
                "expires": items[name].expires.isoformat() if items[name].expires else None,
                "min": items[name].minimum,
            }
            for name in shown
        ]
        return json.dumps(rows) + "\n"
    if not shown:
        return "The pantry is empty.\n"
    lines = []
    for name in shown:
        item = items[name]
        line = "%s  %g" % (name, item.qty)
        if item.unit:
            line += " " + item.unit
        if item.expires:
            line += "  expires " + item.expires.isoformat()
            if item.expires < today:
                line += " (expired)"
        lines.append(line + "\n")
    return "".join(lines)
