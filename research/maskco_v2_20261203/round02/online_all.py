"""Use complete exact evaluation of the shared sixteen-order pool as a control."""

import online
from online_efficient import pool, ranked, split


if __name__ == "__main__":
    online.pool = pool
    online.exact_split = split
    online.ranked = ranked
    online.ARMS = ("distance",)
    online.EXACT_BUDGET = 16
    online.main()
