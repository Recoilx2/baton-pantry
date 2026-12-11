"""Command line: pantry add NAME QTY [--unit U] [--expires YYYY-MM-DD], use NAME QTY, min NAME QTY, shopping, expiring --days N, list."""
import argparse
import datetime
import json
import math
import sys

from pantry import store


def date_arg(text):
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a date (use YYYY-MM-DD): %s" % text)
    return text


def _finite_number(text):
    if "_" in text:
        raise argparse.ArgumentTypeError("not a number: %s" % text)
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %s" % text)
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError("must be a finite number: %s" % text)
    return value


def positive(text):
    value = _finite_number(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be above zero: %s" % text)
    return value


def non_negative(text):
    value = _finite_number(text)
    if value < 0:
        raise argparse.ArgumentTypeError("must not be negative: %s" % text)
    return value


def whole_days(text):
    if "_" in text:
        raise argparse.ArgumentTypeError("must be a whole number of days: %s" % text)
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a whole number of days: %s" % text)
    if value < 0:
        raise argparse.ArgumentTypeError("must not be negative: %s" % text)
    return value


def build_parser():
    parser = argparse.ArgumentParser(prog="pantry", description="A small command-line pantry tracker.")
    parser.add_argument("--file", help="pantry file (default: $PANTRY_FILE or ~/.pantry.json)")
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="add an item to the pantry")
    add.add_argument("name")
    add.add_argument("qty", type=positive)
    add.add_argument("--unit")
    add.add_argument("--expires", type=date_arg, metavar="YYYY-MM-DD")
    use = sub.add_parser("use", help="use stock of an item")
    use.add_argument("name")
    use.add_argument("qty", type=positive)
    min_parser = sub.add_parser("min", help="set an item's minimum")
    min_parser.add_argument("name")
    min_parser.add_argument("qty", type=non_negative)
    shopping = sub.add_parser("shopping", help="list items below their minimum")
    shopping.add_argument("--json", action="store_true", help="print a JSON array")
    expiring = sub.add_parser("expiring", help="list items expiring soon")
    expiring.add_argument("--days", required=True, type=whole_days, metavar="N")
    expiring.add_argument("--json", action="store_true", help="print a JSON array")
    list_parser = sub.add_parser("list", help="list what is in the pantry")
    list_parser.add_argument("--json", action="store_true", help="print a JSON array")
    return parser


def cmd_add(args, items, out):
    store.add(items, args.name, args.qty, args.unit, args.expires)
    out.write("added %g %s\n" % (args.qty, args.name))
    return True


def cmd_use(args, items, out):
    store.use(items, args.name, args.qty)
    out.write("used %g %s\n" % (args.qty, args.name))
    return True


def cmd_min(args, items, out):
    changed = store.set_minimum(items, args.name, args.qty)
    if args.qty > 0:
        out.write("minimum %g %s\n" % (args.qty, args.name))
    else:
        out.write("minimum cleared for %s\n" % args.name)
    return changed


def write_json(rows, out):
    out.write(json.dumps(rows) + "\n")
    return False


def cmd_shopping(args, items, out):
    rows = store.below_minimum(items)
    if args.json:
        return write_json(
            [
                {
                    "name": name,
                    "qty": item["qty"],
                    "unit": item.get("unit"),
                    "min": item["min"],
                    "needed": needed,
                }
                for name, item, needed in rows
            ],
            out,
        )
    if not rows:
        out.write("Nothing to buy.\n")
    for name, item, needed in rows:
        unit = " " + item["unit"] if item.get("unit") else ""
        line = "%s  %g%s  min %g%s  need %g%s" % (
            name,
            item["qty"],
            unit,
            item["min"],
            unit,
            needed,
            unit,
        )
        out.write(line + "\n")
    return False


def list_line(name, item, today):
    line = "%s  %g" % (name, item["qty"])
    if item["unit"]:
        line += " " + item["unit"]
    if item["expires"]:
        line += "  expires " + item["expires"]
        if item["expires"] < today:
            line += " (expired)"
    return line


def cmd_expiring(args, items, out):
    rows = store.expiring(items, args.days)
    if args.json:
        return write_json(
            [
                {
                    "name": name,
                    "qty": item["qty"],
                    "unit": item.get("unit"),
                    "expires": item["expires"],
                    "days_left": days_left,
                }
                for name, item, days_left in rows
            ],
            out,
        )
    if not rows:
        out.write("Nothing expiring.\n")
    today = store.today().isoformat()
    for name, item, _days_left in rows:
        out.write(list_line(name, item, today) + "\n")
    return False


def cmd_list(args, items, out):
    shown = [name for name in sorted(items) if not store.is_tracked(items[name])]
    if args.json:
        return write_json(
            [
                {
                    "name": name,
                    "qty": items[name]["qty"],
                    "unit": items[name].get("unit"),
                    "expires": items[name].get("expires"),
                    "min": items[name].get("min"),
                }
                for name in shown
            ],
            out,
        )
    if not shown:
        out.write("The pantry is empty.\n")
    today = store.today().isoformat()
    for name in shown:
        out.write(list_line(name, items[name], today) + "\n")
    return False


COMMANDS = {
    "add": cmd_add,
    "use": cmd_use,
    "min": cmd_min,
    "shopping": cmd_shopping,
    "expiring": cmd_expiring,
    "list": cmd_list,
}


def main(argv=None, out=None):
    out = out or sys.stdout
    args = build_parser().parse_args(argv)
    path = args.file or store.default_path()
    items = store.load(path)
    try:
        changed = COMMANDS[args.command](args, items, out)
    except store.Refusal as refused:
        sys.stderr.write(str(refused) + "\n")
        return 2
    if changed:
        store.save(path, items)
    return 0


if __name__ == "__main__":
    sys.exit(main())
