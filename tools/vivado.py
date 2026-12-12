"""Run out-of-context comparisons. Retain compact evidence from the actual reports."""
import argparse
import csv
import os
from pathlib import Path
import re
import subprocess

CASES = {
    "skid": ("skid", "Quick", [(0, 0), (1, 0), (2, 1)]),
    "wait-control": ("skid", "Default", [(0, 0)]),
}


def first(text, pattern):
    match = re.search(pattern, text)
    if not match:
        raise ValueError(f"missing report field {pattern}")
    return match[1]


def read_result(label, top, size, banks, part, placement):
    with Path(label + ".csv").open() as f:
        row, = csv.DictReader(f)
    if [row[k] for k in ("top", "parameter", "banks", "part", "stage", "ns")] != [
            top, str(size), str(banks), part, "route_design", "10.0"]:
        raise ValueError(f"wrong routed design for {label}")
    log = Path(label + ".log").read_text(errors="replace")
    if "Exiting Vivado" not in log or "ERROR:" in log:
        raise ValueError(f"incomplete run {label}")
    route = Path(label + ".route.rpt").read_text()
    util = Path(label + ".util.rpt").read_text()
    timing = Path(label + ".time.rpt").read_text()
    row["placement"] = placement
    row["routable"] = first(route, r"of routable nets\.+\s*:\s*(\d+)")
    row["routed"] = first(route, r"of fully routed nets\.+\s*:\s*(\d+)")
    row["errors"] = first(route, r"of nets with routing errors\.+\s*:\s*(\d+)")
    if row["routed"] != row["routable"] or int(row["errors"]) or not int(row["routed"]):
        raise ValueError(f"route not complete for {label}")
    for title, key in (("Slice LUTs", "lut_sites"), ("Register as Flip Flop", "ff"),
                       ("Block RAM Tile", "bram_tiles"), ("DSPs", "dsp"),
                       ("LUT as Memory", "lut_memory")):
        value = first(util, r"\|\s*" + title + r"\*?\s*\|\s*([\d.]+)")
        if key in row and float(row[key]) != float(value):
            raise ValueError(f"utilization mismatch for {key}")
        row[key] = value
    slacks = re.findall(r"Slack \(\w+\)\s*:\s*([-\d.]+)ns", timing)
    # The fabric clock is the only clock and all ports are unconstrained.
    for i, key in enumerate(("setup_slack_ns", "hold_slack_ns")):
        if abs(float(slacks[i]) - float(row[key])) > 0.001:
            raise ValueError(f"timing summary and register path disagree for {key}")
    row["setup_from"] = first(timing, r"Source:\s+(\S+)")
    row["setup_to"] = first(timing, r"Destination:\s+(\S+)")
    row["data_ns"] = first(timing, r"Data Path Delay:\s+([\d.]+)ns")
    row["logic_ns"] = first(timing, r"Data Path Delay:.*?logic ([\d.]+)ns")
    row["route_ns"] = first(timing, r"Data Path Delay:.*?route ([\d.]+)ns")
    return row


def run(case, collect):
    design, placement, configurations = CASES[case]
    part = os.getenv("PART", "xc7z010iclg225-1L")
    dest = Path("results")
    dest.mkdir(exist_ok=True)
    Path("build").mkdir(exist_ok=True)
    rows = []
    for size, banks in configurations:
        label = f"build/{design}_{size}_{banks}"
        if placement == "Quick":
            label += "_quick"
        if not collect:
            cmd = [os.getenv("VIVADO", "vivado"), "-mode", "batch", "-nojournal", "-nolog",
                   "-source", "tools/implement.tcl", "-tclargs", design, str(size), str(banks),
                   part, "10.0", placement]
            print(*cmd, flush=True)
            with open(label + ".log", "w") as log:
                subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=3600)
        row = read_result(label, design, size, banks, part, placement)
        rows.append(row)
        print(label, "routed", row["routed"], "setup ns", row["setup_slack_ns"], flush=True)
    if len({r["tool"] for r in rows}) != 1:
        raise ValueError("use the same tool version for all variants")
    filename = "vivado_wait_default.csv" if case == "wait-control" else "vivado.csv"
    with (dest / filename).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", nargs="*", help="skid, wait-control (default all)")
    parser.add_argument("--collect", action="store_true", help="use existing local build reports")
    args = parser.parse_args()
    for case in args.cases or CASES:
        if case not in CASES:
            parser.error(f"unknown design {case}")
        run(case, args.collect)
