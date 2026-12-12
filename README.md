# Warp loads under backpressure

A 32-lane load may touch many sectors. The experiment keeps every request unchanged and varies how soon the next request can enter. **Prefer REFILL for throughput once timing is closed.** SKID removes a combinational ready dependency and absorbs one more vector. It matched REFILL's total cycles for the 12 continuous nonempty streams. In the same Quick placement flow SKID used 2,025 flip-flops against 1,008 for REFILL and missed the 10 ns internal target by 4.096 ns against 3.026 ns. Reserve the slot for an integration that needs registered ready or earlier acceptance.

![Cycles by ready schedule](results/pressure.svg)

## Contract

```text
32 aligned byte addresses + mask + tag
                  │ ready / valid
        [optional fall-through slot]     SKID only
                  ↓
         stored words + pending lanes
                  ↓
      lowest pending lane → sector compare → lane mask
                                 └────────→ unique word mask
                  ↓ ready / valid
          base, lanes, words, tag, last
```

Each active lane requests one naturally aligned 32-bit word. Lane zero occupies the low 32 bits. The 16-bit tag identifies a vector. An edge transfers when valid and ready are high. Sources hold payload while blocked. Synchronous reset wins and cancels both slots. A zero mask produces no beat. Lower address bits 1 and 0 are ignored. Misaligned and cross-sector words are outside the contract.

The lowest remaining lane chooses the next 32-byte sector. All matching lanes leave together on transfer. For address a, base = a & ~31 and word = (a >> 2) & 7. The descriptor records recipients and unique words. A data return path would need each recipient's word index as well.

For lane addresses 0,4,…,124, the first descriptor has base 0, lanes 0x000000ff and words 0xff. A broadcast of address 28 has lanes 0xffffffff and words 0x80. With a starting address of 0xfffffffc, lane 1 wraps to address 0. The first sector in that case is still 0xffffffe0.

| Mode | Admission rule | Consequence |
|---|---|---|
| 0 WAIT | core empty | One admission bubble per vector |
| 1 REFILL | empty or ready on final output | Same-edge replacement, combinational downstream ready path |
| 2 SKID | slot full bit clear | Bypass on an available core. Otherwise save a nonempty request until the core takes it. |

[skid.sv](skid.sv) instantiates the unchanged [core](coalescer.sv). SKID can consume an empty input with a busy core if its slot is empty. A full slot deasserts input ready even on the edge it drains. When empty, input can replace a departing final beat directly. Reset discards unaccepted output and buffered work. [Warp Lab](Warp_Lab.html) illustrates the two original policies.

## Reproduce

Use Python 3.10 or newer with assertions enabled. Run `python3 tools/audit.py` to check the saved evidence using the standard library. To rebuild in a clean temporary directory, start at this repository's root on Linux or WSL with Git, GNU Make and g++. Ubuntu 24.04 with Python 3.12 and the pinned packages was used for the reference runs.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
export VERILATOR=$(command -v verilator-cli)
export YOSYS=$(command -v yowasp-yosys)
make reproduce
```

Use `make regression` for the shorter suite. `make full` rebuilds results in this checkout. Individual commands are listed below.

```sh
make test bench wave protocol
make mutants formal synth area
```

For the baseline, [sim.cpp](sim.cpp) predicts handshakes on every cycle, grouping complete requests by first encounter. The two seed-2027 configurations received **the same 20,040 vectors**, each checking 156,892 sectors, 33/33 active-population bins and 33/33 sector-count bins. WAIT saw 91,398 blocked cycles, REFILL 91,467 and 19,102 simultaneous transfers. Compare [WAIT](results/test0.txt) and [REFILL](results/test1.txt) against [fresh original runs](archive/local-baseline). Their randomized driver consumes different timing draws after handshakes diverge.

[protocol.cpp](protocol.cpp) independently groups recipients by exact address, merges by sector and sorts by the least active lane. A queue of accepted transactions checks valid output even on blocked cycles without predicting internal latency. It checks held payload, no orphans, word masks, conservation, order and eventual drain. Specific stimulus checks mode-specific admission during a stalled last beat, a full slot, simultaneous replacement, reset, long backpressure and zero masks. The last short run reads [replay.txt](replay.txt), hexadecimal tag, mask, stride in words and base in bytes. Inspect [skid.vcd](results/skid.vcd) during the first low-ready burst and compare `full`, `out_last`, `in_ready` and `out_tag`. [waveform.vcd](waveform.vcd) shows the original refill driver.

### Verification evidence

* Each mode passed 3,000 vectors per seed for 2027, 2028 and 2029 in the new suite. Sector totals were 31,812, 31,695 and 31,437. [SKID log](results/mode2_random.csv) includes empty vectors. The repeated stimuli across modes are paired comparisons.
* The [cross](results/mode2_cross.csv) covers **643/643** feasible bins in each mode using separate constructed witnesses. Missing feasible combinations = 0. Upper bounds 0, 1, 8, 16, 31, 32 define disjoint population buckets. With p active lanes and s sectors, distinct words require s ≤ p ≤ 8s. At least one repeated address requires p > s ≥ 1. Empty implies no stall. One beat admits no stall or only-beat stall. Longer vectors add first/final and, from three beats, interior. The classifier records the first stall. [verify.py](verify.py) enumerates feasibility independently.
* [Six mutations](results/mutations.txt) were compiled separately and detected by the original scoreboard. Skipping lane 31, early refill and premature last first broke ready. Word reversal broke the word mask. Wrong sector priority and advance under stall broke the sector comparison. An initial always-last injection violated reset test setup, so the recorded variant asserts early on a full word mask and reaches the scoreboard.
* [SAT checks](results/proofs.txt) use two samples with assertions on the second from arbitrary state, a 30 s solver limit per variant. The two controls pass. The injected change removes the ready guard, so a stalled beat loses lanes. Its counterexample is the intended FAIL. No compiler error or timeout counts as a detection.
* A single full-width progress query hit a 180 s host cap. [Split checks](results/progress.txt) proved that for each possible lowest pending lane, its output bit is high, leaving all addresses and higher mask bits free. One arbitrary sample per case, 20 s solver limit each, 300 s host cap. Combined with lane removal, no reset and continuously ready output, a nonempty core vector drains in at most its population in transfers. The proof covers the core, with REFILL enabled for the split query. Buffer sequencing and full address grouping rely on simulation.

## Matched schedules

[pressure.csv](results/pressure.csv) counts from first acceptance through final handshake inclusive. Each stream has 1,024 nonempty vectors. Schedule 0 is always ready, 1 accepts the first six of every eleven ticks, 2 uses MT19937 seed 2027 with draw modulo 100 below 63. Schedules are indexed by cycle independent of traffic. Inputs stay valid and stable until accepted. Blocked input/output count valid without ready. Latency is final transfer index minus acceptance index, excluding zero masks. Throughput is accepted vectors per elapsed tick.

| Aligned schedule | WAIT cycles | REFILL cycles | SKID cycles | REFILL mean latency | SKID mean latency |
|---|---:|---:|---:|---:|---:|
| Always | 5,120 | 4,097 | 4,097 | 4.00 | 7.00 |
| Periodic | 9,011 | 7,507 | 7,507 | 7.33 | 13.66 |
| Random | 7,543 | 6,513 | 6,513 | 6.36 | 11.71 |

For W vectors of S sectors without stalls, WAIT uses W(S+1) cycles. REFILL and SKID use WS+1. At S=4 the saving is 1,023/5,120 = 19.98%. Under periodic stalls the saving is 1,504 cycles because admission bubbles interact with the ready window. Earlier acceptance can increase observed latency. These are simulation ticks. There is no cache, DRAM, response path or GPU scheduler here.

[synth](results/cells0.json) reproduces the handoff counts. For comparison `make area` flattens the same wrapper for all modes with Yosys 0.71, no ABC. [WAIT](results/area0.json), [REFILL](results/area1.json) and [SKID](results/area2.json) give 5,599, 5,601 and 7,657 generic cells including one scope record each. The storage cost is visible even when the added slot saves no cycles. See [FPGA measurements](FPGA.md) for the separate routing experiment.

## Provenance

This standalone snapshot imports the [AI-generated baseline](archive/handoff), [baseline rerun](archive/local-baseline) and subsequent AI-assisted implementation, tests and measurements from the private architecture portfolio at `8d3357b63f31`. The import preserves the recorded results. Its commit represents packaging, with no individual authorship claim. Run `make -C archive/handoff test bench wave` in a copy to exercise the original drivers.
