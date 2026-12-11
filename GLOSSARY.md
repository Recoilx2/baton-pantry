# Glossary

Canonical terms for the pantry tracker (spec #3).

- **Minimum** — the per-item quantity that should be kept on hand.
- **Below its minimum** — an item whose current quantity is strictly less than its minimum.
- **Used-up item** — an item whose quantity has reached zero.
- **Tracked item** — a used-up item remembered only because it has a minimum; off `list` and appearing only on `shopping`.
- **Shopping** — the items below their minimum, with the amount needed for each.
- **Expiring item** — an item with an expiry date in the window asked about.
- **needed** — minimum minus current quantity.
- **days_left** — whole days from today to the expiry date.
