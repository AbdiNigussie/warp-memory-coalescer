# Routed FPGA experiments

## What the clock means

The upstream MotorControl-SoC project selects **xc7z010iclg225-1L**. This experiment used the same part with Vivado 2024.1 build 5076996. The processor project supplied no usable board timing contract for these interfaces. The **10.000 ns** test clock is an experimental choice. Every variant has a single clock and the same target.

```tcl
create_clock -name core -period 10.0 [get_ports clk]
```

[Implementation script](tools/implement.tcl) runs out-of-context synthesis with rebuilt hierarchy, optimization, placement, routing, utilization, timing and route-status reports. Worst setup and hold are taken from internal register-to-register paths. Positive slack means the reported check passed. Negative setup slack means that path misses the target, even if the routing itself completed.

Out-of-context ports have no package pins, input delays or output delays. Vivado warns that external connections lack partition pin locations. Port timing and any combinational path through the enclosing interconnect are **unmeasured**. The route counts cover the routable internal nets. No bitstream, board run, external clock characterization, power result or ARM timing result is included. In particular, the registered upstream ready path in SKID is visible in RTL, but its system-level timing benefit is unknown.

Vivado also warns that HD.CLK_SRC is unset. There is no enclosing clock-buffer location in this experiment, so clock insertion delay and skew estimates are incomplete. Even a positive margin of a few hundredths of a nanosecond is insufficient to assert system timing closure.

## Routed results

All four completed builds routed every routable net with zero reported routing errors. Each reported zero block RAM tiles and zero DSPs. Only WAIT had positive setup slack at 10 ns. All reported hold slacks are positive. These values are conditional on the clock and interface assumptions above.

| Design | Placement | Setup ns | Hold ns | LUT | FF | LUT memory | Routed nets |
|---|---|---:|---:|---:|---:|---:|---:|
| WAIT | Quick | +0.068 | +0.239 | 956 | 1,008 | 0 | 1,791 |
| REFILL | Quick | −3.026 | +0.220 | 976 | 1,008 | 0 | 1,769 |
| SKID | Quick | −4.096 | +0.175 | 1,499 | 2,025 | 0 | 2,831 |
| WAIT control | Default | +0.188 | +0.254 | 956 | 1,008 | 0 | 1,790 |

## Reproduce

Run from the repository root in an environment with Vivado on PATH, or set VIVADO to the full launcher path. Use one flow at a time. The output directory is ignored because full Vivado logs contain local paths and implementation metadata.

```sh
python3 tools/vivado.py skid
python3 tools/vivado.py wait-control
# After the same runs, collect the local reports again without invoking Vivado
python3 tools/vivado.py --collect
```

`make fpga` runs the full comparison. The collector checks completion, top, parameters, part, period, utilization, routed net counts, error count and both slack values before exporting compact results. Use a fresh checkout to compare another part with the PART override. Keep the matching local reports for collection. For each design the ignored build directory contains .xdc, .log, .time.rpt, .util.rpt, .route.rpt and .csv files. The tool used its installed Tcl store when the local store was unwritable.

## Coalescer

The initial default WAIT run routed with +0.188 ns setup and +0.254 ns hold, using 956 LUTs and 1,008 flip-flops. [Default placement control](results/vivado_wait_default.csv) is retained separately. Default REFILL stopped after over 14 minutes without progress in post-placement timing optimization. Its placement estimate is excluded. The matched comparison uses `place_design -directive Quick` for all three policies and default routing. A different placement directive can change the path delay. Never mix the two WAIT rows to rank policies.

[Matched coalescer results](results/vivado.csv) use parameter 0 for WAIT, 1 for REFILL and 2 for SKID. Here banks denotes the extra slot. The wrapper keeps the 32 separate 32-bit addresses, lane mask and tag. Synthesis removes the unused low address bits. The reported data-path delays include logic and routing. Clock skew and setup requirements also contribute to slack.

REFILL's worst path runs from remaining bit 7 to a stored address clock enable. Routing contributes 9.171 of its 12.773 ns data delay. SKID breaks the external ready dependence but retains a high-fanout internal storage decision. Its worst path runs from remaining bit 7 to a buffer enable, with 10.061 of 13.807 ns in routing. Adding that slot costs 1,017 flip-flops in this implementation. The result motivates reworking the enable path before depending on the same-cycle policy at this clock.
