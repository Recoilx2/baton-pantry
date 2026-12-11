"""Command line: pantry add NAME QTY [--unit U] [--expires YYYY-MM-DD], use NAME QTY, min NAME QTY, shopping, expiring --days N, list."""
import argparse
import datetime
import math
import sys

from pantry import store


def date_arg(text):
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a date (use YYYY-MM-DD): %s" % text)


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


def main(argv=None, out=None):
    out = out or sys.stdout
    args = build_parser().parse_args(argv)
    path = args.file or store.default_path()
    if args.command == "add":
        out.write(store.add(path, args.name, args.qty, args.unit, args.expires))
        return 0
    if args.command == "list":
        out.write(store.list_view(path, store.today(), args.json))
        return 0
    if args.command == "shopping":
        out.write(store.shopping(path, args.json))
        return 0
    if args.command == "expiring":
        out.write(store.expiring(path, store.today(), args.days, args.json))
        return 0
    try:
        if args.command == "use":
            out.write(store.use(path, args.name, args.qty))
            return 0
        if args.command == "min":
            out.write(store.set_minimum(path, args.name, args.qty))
            return 0
    except store.Refusal as refused:
        sys.stderr.write(str(refused) + "\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
