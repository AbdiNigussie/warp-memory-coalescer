"""Audit small checked-in evidence without requiring a simulator, GPU or FPGA license."""
import csv
import math
from pathlib import Path
import subprocess as sp
import sys
from xml.etree import ElementTree

if not __debug__:
    raise RuntimeError("run with assertions enabled")
root = Path(__file__).resolve().parents[1]
def table(name):
    with (root/"results"/name).open(encoding="utf8") as f:
        return list(csv.DictReader(f))

def script(directory, *cmd):
    sp.run([sys.executable,*cmd],cwd=directory,check=True,stdout=sp.DEVNULL)

def baseline():
    original = root/"archive/handoff/results"
    rerun = root/"archive/local-baseline"
    for path in original.iterdir():
        if path.name != "compile.txt":
            assert path.read_text()==(rerun/path.name).read_text(), path
    print("PASS stored handoff versus baseline results")

def coalescer():
    script(root,"compare.py")
    for mode in range(3):
        if mode<2:
            for name in (f"bench{mode}.csv",f"test{mode}.txt"):
                assert (root/"results"/name).read_text()==(root/"archive/local-baseline"/name).read_text()
        cross=table(f"mode{mode}_cross.csv")
        assert len(cross)==643==len({tuple(r.values()) for r in cross})
        assert sum(int(r["hits"]) for r in cross)==643
    assert len((root/"results/mutations.txt").read_text().splitlines())==6
    proof=(root/"results/proofs.txt").read_text()
    assert proof.count("SUCCESS!")==2 and proof.count("FAIL!")==1 and "stall_fault=True" in proof
    assert (root/"results/progress.txt").read_text().startswith("32/32")
    rows=table("pressure.csv")
    assert len(rows)==36
    for r in rows:
        cycles=int(r["cycles"])
        assert math.isclose(float(r["warps_per_cycle"]),1024/cycles,rel_tol=1e-5)
        assert int(r["accepted"])==1024 and int(r["max_latency"])>=float(r["mean_latency"])
        if r["mode"]!="0":
            assert cycles==int(r["sectors"])+int(r["blocked_out"])+1
    print("PASS coalescer throughput, coverage, proofs and controls")

def implementation():
    from vivado import CASES
    parts=set()
    for name,(top,placement,configs) in CASES.items():
        file="vivado_wait_default.csv" if name=="wait-control" else "vivado.csv"
        rows=table(file)
        for row,(size,banks) in zip(rows,configs,strict=True):
            parts.add((row["tool"],row["part"],row["ns"]))
            assert (row["top"],row["stage"],row["placement"])==(top,"route_design",placement)
            assert (int(row["parameter"]),int(row["banks"]))==(size,banks)
            assert int(row["routable"])==int(row["routed"])>0 and int(row["errors"])==0
            assert int(row["ff"])>0 and int(row["lut_sites"])>=int(row["lut_memory"])>=0
            assert float(row["bram_tiles"])>=0 and int(row["dsp"])>=0
            assert row["setup_from"] and row["setup_to"]
            assert math.isclose(float(row["data_ns"]),float(row["logic_ns"])+float(row["route_ns"]),abs_tol=.002)
            assert all(math.isfinite(float(row[k])) for k in ("setup_slack_ns","hold_slack_ns"))
    assert len(parts)==1
    print("PASS saved Vivado route status, paths and matched settings")

baseline()
coalescer()
implementation()
for svg in (root/"results").glob("*.svg"):
    ElementTree.parse(svg)
for wave in (root/"results").glob("*.vcd"):
    assert "$enddefinitions" in wave.read_text() and wave.stat().st_size < 150000
