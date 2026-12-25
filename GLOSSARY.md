# Pantry

A command-line tracker for what food and supplies are in a pantry, how much of each is kept on hand, and when they expire.

## Language

**Item**:
A named food or supply tracked in a pantry, with a quantity and an optional unit and expiry date.
_Avoid_: product, entry, stock

**Pantry list**:
The items with a quantity above zero.
_Avoid_: inventory, stock list

**Minimum**:
The quantity of an item its owner wants kept on hand. An item with no minimum has no shopping target.
_Avoid_: threshold, reorder point, par level

**Used-up item**:
An item whose quantity is zero but which is still tracked because it has a minimum.
_Avoid_: depleted item, out-of-stock item, empty item

**Need**:
The amount by which an item below its minimum falls short of it.
_Avoid_: shortfall, deficit, required amount

**Shopping list**:
The items below their minimum, each with its need.
_Avoid_: buy list, wish list

**Expiry date**:
The optional calendar date attached to an item; an item is expired once that date is before today.
_Avoid_: expiration date, best-before date
