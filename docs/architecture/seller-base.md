# Seller base (hint from OpenStreetMap)

What it is: a shared table `seller_base` (merchant key, category, share, number of places) loaded from
`backend/app/data/seller_base.csv`. It is a reference list, not a record of people: no user, amount or date.

How it is used: `merchant_hints.leader` asks it last, for an operation in the review queue whose merchant nobody has
voted for and the catalogue does not know. The result is a hint with `basis: "base"` («Возможно, это: Кафе»). It never
sets a category: nothing in totals, limits or forecasts moves until the person accepts it.

Which names are loaded (`services/seller_base.py`): two or more places, 90 % or more in one spending category, a
category a crowd may vote on, and a key the application would make itself. One-place names are left out.

Why these thresholds. Measured on 6 749 spending operations of nine accounts and on 17 statements (29.12.2026):
names with two or more places agreed with the category the person or the keyword list had given in 92 % of distinct
names (34 of 37), names with one place in 67 % (10 of 15). The base covered about 7 % of the operations that were
still without a category (5 % of their amount). The larger share of the queue is transfers and payments without a
merchant name; the base cannot help there.

Updating: `python -m app.seller_base_cli path/to/name_index.csv` replaces the table (the file may carry a `usable`
column; the thresholds above are applied again). The shipped file is loaded when the table is empty, at start.

Source and licence: OpenStreetMap, © OpenStreetMap contributors, ODbL
(https://www.openstreetmap.org/copyright). The hint's tooltip names the source. The privacy policy and the help page
on categories must name it too; that text is not changed here.

Not done: Kazakhstan business registers (ОКЭД by name or БИН), MCC from open banking, a check of the categories by hand
on a larger sample.
