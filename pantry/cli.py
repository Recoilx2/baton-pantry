"""Command line: pantry add NAME QTY [--unit U] [--expires YYYY-MM-DD],
pantry use NAME QTY, pantry min NAME QTY, pantry shopping, pantry expiring
--days N, pantry list."""
import argparse
import datetime
import json
import sys

from pantry import store


def date_arg(text):
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a date (use YYYY-MM-DD): %s" % text)
    return text


def positive(text):
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %s" % text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be above zero: %s" % text)
    return value


def min_qty(text):
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %s" % text)
    if value < 0:
        raise argparse.ArgumentTypeError("must not be negative: %s" % text)
    return value


def whole_days(text):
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
    list_parser = sub.add_parser("list", help="list what is in the pantry")
    list_parser.add_argument("--json", action="store_true",
                             help="output the view as a JSON array")
    use = sub.add_parser("use", help="use a quantity of an item")
    use.add_argument("name")
    use.add_argument("qty", type=positive)
    min = sub.add_parser("min", help="set or clear an item's minimum")
    min.add_argument("name")
    min.add_argument("qty", type=min_qty)
    shopping_parser = sub.add_parser("shopping", help="list items below their minimum")
    shopping_parser.add_argument("--json", action="store_true",
                                 help="output the view as a JSON array")
    expiring = sub.add_parser("expiring", help="list items expiring within N days")
    expiring.add_argument("--days", required=True, type=whole_days, metavar="N")
    expiring.add_argument("--json", action="store_true",
                          help="output the view as a JSON array")
    return parser


def cmd_add(args, items, out):
    store.add(items, args.name, args.qty, args.unit, args.expires)
    out.write("added %g %s\n" % (args.qty, args.name))
    return True


def cmd_use(args, items, out):
    try:
        store.use(items, args.name, args.qty)
    except ValueError as exc:
        sys.stderr.write("%s\n" % exc)
        raise SystemExit(2)
    out.write("used %g %s\n" % (args.qty, args.name))
    return True


def item_line(name, item, today):
    line = "%s  %g" % (name, item["qty"])
    if item["unit"]:
        line += " " + item["unit"]
    if item["expires"]:
        line += "  expires " + item["expires"]
        if item["expires"] < today:
            line += " (expired)"
    return line


def list_rows(items):
    """The pantry list: items with a quantity above zero, sorted by name."""
    return [(name, items[name]) for name in sorted(items) if items[name]["qty"] > 0]


def list_item(name, item):
    return {"name": name, "qty": item["qty"], "unit": item.get("unit"),
            "expires": item.get("expires"), "min": item.get("min")}


def cmd_list(args, items, out):
    today = store.today().isoformat()
    rows = list_rows(items)
    if args.json:
        out.write(json.dumps([list_item(name, item) for name, item in rows]))
        return False
    if not rows:
        out.write("The pantry is empty.\n")
    for name, item in rows:
        out.write(item_line(name, item, today) + "\n")
    return False


def shopping_item(name, item, need):
    return {"name": name, "qty": item["qty"], "min": item.get("min"),
            "needed": need, "unit": item.get("unit")}


def cmd_shopping(args, items, out):
    rows = store.below_minimum(items)
    if args.json:
        out.write(json.dumps([shopping_item(name, item, need) for name, item, need in rows]))
        return False
    if not rows:
        out.write("Nothing to buy.\n")
    for name, item, need in rows:
        unit = " " + item["unit"] if item["unit"] else ""
        out.write("%s  need %g%s (have %g, min %g%s)\n"
                  % (name, need, unit, item["qty"], item["min"], unit))
    return False


def expiring_item(name, item):
    return {"name": name, "qty": item["qty"], "unit": item.get("unit"),
            "expires": item.get("expires")}


def cmd_expiring(args, items, out):
    rows = store.expiring(items, args.days)
    if args.json:
        out.write(json.dumps([expiring_item(name, item) for name, item in rows]))
        return False
    if not rows:
        out.write("Nothing expiring.\n")
    today = store.today().isoformat()
    for name, item in rows:
        out.write(item_line(name, item, today) + "\n")
    return False


def cmd_min(args, items, out):
    if args.qty == 0:
        store.clear_min(items, args.name)
        out.write("cleared minimum %s\n" % args.name)
    else:
        store.set_min(items, args.name, args.qty)
        out.write("minimum %g %s\n" % (args.qty, args.name))
    return True


COMMANDS = {"add": cmd_add, "list": cmd_list, "use": cmd_use, "min": cmd_min,
            "shopping": cmd_shopping, "expiring": cmd_expiring}


def main(argv=None, out=None):
    out = out or sys.stdout
    args = build_parser().parse_args(argv)
    path = args.file or store.default_path()
    items = store.load(path)
    if COMMANDS[args.command](args, items, out):
        store.save(path, items)
    return 0


if __name__ == "__main__":
    sys.exit(main())
