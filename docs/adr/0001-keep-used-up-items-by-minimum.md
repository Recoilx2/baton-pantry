# Keep used-up items that have a minimum

When `use` takes an item's quantity to zero, the item leaves the pantry list, but its record stays as a used-up item if it has a minimum: its unit, expiry date, and minimum remain, and adding more revives it. An item with no minimum is dropped when used up, while `min NAME QTY` can create a zero-quantity item so a minimum can be declared for a staple that is out of stock. This keeps the shopping list useful across the full cycle of running out and restocking without accumulating empty records for items nobody tracks a minimum for.

## Considered Options

- **Delete the record at zero quantity**: simpler, but loses the minimum and turns "running low" into "unknown item" until it is added again.
- **Keep every zero-quantity record**: preserves history, but leaves stale hidden records for items with no minimum.
- **Keep a separate list of orphan minimums**: preserves shopping entries, but splits an item's identity across two records and loses its unit and expiry date.
