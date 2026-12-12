"""Cross-check the no-stall experiments against an independent cycle equation."""
import csv
from pathlib import Path

def load(mode):
    with Path(f"results/bench{mode}.csv").open() as f:
        return list(csv.DictReader(f))

a, b = load(0), load(1)
assert len(a) == len(b) == 7
for old, new, count in zip(a, b, [1, 4, 5, 8, 16, 32, 4]):
    assert old["pattern"] == new["pattern"]
    for mode, row in enumerate([old, new]):
        n = int(row["warps"])
        assert int(row["sectors"]) == n*count
        assert int(row["cycles"]) == n*count + (1 if mode else n)
    print(f"{old['pattern']:18} {int(old['cycles'])/int(new['cycles']):.3f}x in simulated cycles")
