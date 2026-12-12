# 01 · A 32-lane load coalescer

**Question.** Can the last output of one warp and the acceptance of a new warp share a clock edge?

## Contract

- The input carries 32 naturally aligned 4-byte load addresses, an active mask and a 16-bit tag. Lane 0 occupies the low 32 bits. The lower two address bits are ignored, so misaligned words are outside the contract.
- A rising edge with valid and ready transfers one item. Hold the input stable while blocked. Synchronous reset cancels pending work and takes priority over transfers. An empty mask is consumed without producing a response.
- The module contains one pending vector. Each output describes one 32-byte sector. It includes a 32-bit aligned base address, the tag, a lane mask, an eight-bit word mask and a last flag. Multiple lanes can request the same word. These are request descriptors. A load return path would also need each lane's word index.
- The lowest pending lane chooses the next sector. All pending lanes with that sector leave together on a successful output transfer. If the consumer stalls, all output fields remain stable. The REFILL option allows a new input on the last successful transfer. With REFILL disabled, the vector must drain before input becomes ready.

For lane address `a` the base is `a & ~31`, and the word index is `(a >> 2) & 7`. For an aligned input with lane addresses `0, 4, ..., 124`, the first output has base 0, lanes `0x000000ff` and words `0xff`. At the other extreme, when every lane reads address 0 the lane mask is `0xffffffff` and the word mask is `0x01`.

## Reproduce

```sh
make test bench wave
./build1/Vcoalescer 1 2028 20000
make mutants
make synth formal
```

The first numerical argument of the executable must match its build directory. The remaining arguments select seed and random vector count. Inspect `waveform.vcd` in a waveform viewer. Start with `rst`, `in_valid`, `in_ready`, `out_valid`, `out_ready`, `out_tag`, `out_lanes`, `out_words` and `out_last`. The VCD time unit is arbitrary for this cycle model.

## Verification evidence

`sim.cpp` builds a queue of expected sector descriptors using a C++ search through a list of groups. On every cycle it compares all valid output fields and both handshake decisions against the RTL. Independent random streams select input content and ready/valid timing. It also interrupts a partially drained request with reset.

| Seed 2027 | Wait for empty | Refill on last |
| --- | ---: | ---: |
| Directed + random input vectors | 40 + 20,000 | 40 + 20,000 |
| Output sectors checked | 156,892 | 156,892 |
| Blocked output cycles | 91,398 | 91,467 |
| Simultaneous input and output transfers | 0 | 19,102 |
| Active-lane count bins hit | 33/33 | 33/33 |
| Sector count bins hit | 33/33 | 33/33 |

The two designs receive the same request sequence. Handshake timing differs. These bins cover individual counts from 0 to 32. They do not establish cross-coverage, code coverage or exhaustive correctness. Compare [baseline](results/test0.txt) with [refill](results/test1.txt).

[Mutation testing](results/mutations.txt) builds and simulates four separate RTL changes in temporary directories. The harness rejects missing lane 31, reversed word indices, movement while stalled and premature acceptance. A compiler failure does not count as detection.

[Bounded checks](results/proofs.txt) use a two-sample SAT run, checking one transition from arbitrary state. The assertions cover synchronous clearing, mask and tag capture, stability of stored state under stalls, removing emitted lanes, alignment, lane membership and the final flag. The expected FAIL in the last row is a counterexample for intentionally faulty RTL. This limited check leaves full address grouping, progress and end-to-end ordering to other tests. See `formal.svh` for the exact properties.

## Cycle experiment

Each run drives 1,024 identical nonempty vectors, varying only the tag, with input continuously valid and output always ready. Count from the first acceptance through the final transfer inclusive. For S sectors per request and W requests, baseline cycles are W(S + 1). Refill cycles are WS + 1. The difference is W − 1 clock edges for every pattern.

| Pattern | S | Baseline | Refill |
| --- | ---: | ---: | ---: |
| Broadcast | 1 | 2,048 | 1,025 |
| Aligned adjacent words | 4 | 5,120 | 4,097 |
| One-word offset | 5 | 6,144 | 5,121 |
| Stride 2 | 8 | 9,216 | 8,193 |
| Stride 4 | 16 | 17,408 | 16,385 |
| Stride 8 | 32 | 33,792 | 32,769 |

The aligned case saves 1,023 / 5,120 = **19.98% of simulated cycles**. The most scattered case saves only 3.03% because serial sector emission dominates. The change does not reduce the number of sectors. It removes idle cycles between requests.

Yosys generic synthesis without ABC reported 5,598 cells for the baseline and 5,600 for refill in this run. This is a tool-dependent structural count. The refill path adds a combinational dependency from downstream ready and final-sector detection to upstream ready. Synthesis alone leaves clock rate, physical area and wall-time benefit unresolved. A useful extension is a one-entry input buffer with a registered ready path.

## Reference

[NVIDIA CUDA C++ Best Practices Guide, coalesced access to global memory](https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/index.html#coalesced-access-to-global-memory) gives the sector examples motivating the specification. The scheduler and interface here are independent design choices.
