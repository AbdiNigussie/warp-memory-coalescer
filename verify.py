"""Check cross coverage and throughput relationships without a cycle-specific scoreboard."""
import csv
from pathlib import Path

root = Path("results")
def rows(mode, kind):
    with (root/f"mode{mode}_{kind}.csv").open() as f:
        return list(csv.DictReader(f))

def keys():
    for lo, hi in ((0,0),(1,1),(2,8),(9,16),(17,31),(32,32)):
        for k in range(33):
            for dup in range(2):
                if k==0:
                    possible = hi==0 and not dup
                elif dup:
                    possible = hi>k
                else:
                    possible = hi>=k and lo<=8*k
                if not possible:
                    continue
                for pos in ["none","only","first","middle","final"]:
                    if pos=="only" and k!=1: continue
                    if pos in ("first","final") and k<2: continue
                    if pos=="middle" and k<3: continue
                    yield (str(hi),str(k),str(dup),pos)

all_rows=[]
for m in range(3):
    covered=rows(m,"cross")
    assert set(keys())=={tuple(list(r.values())[:4]) for r in covered}
    assert all(r["hits"]=="1" for r in covered)
    for r,control in zip(rows(m,"random"),rows(0,"random"),strict=True):
        assert all(r[k]==control[k] for k in ("seed","vectors","sectors"))
    bench=rows(m,"bench")
    assert len(bench)==12 and len(rows(m,"random"))==3
    for r,control in zip(bench,rows(0,"bench"),strict=True):
        assert all(r[k]==control[k] for k in ("pattern","schedule","accepted","sectors"))
        if m and r["schedule"]=="0":
            assert int(control["cycles"])-int(r["cycles"])==1023
    all_rows.extend(bench)
with (root/"pressure.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,all_rows[0].keys(),lineterminator="\n")
    w.writeheader()
    w.writerows(all_rows)
print(f"PASS {len(covered)} feasible cross bins per mode, 36 bench rows")
