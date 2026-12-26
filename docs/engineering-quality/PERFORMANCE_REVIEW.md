# THERMOSIM AI: performance review

Measured on this laptop (RTX 5070) in 64-bit precision, on 101 grid points per direction and 201 times:

| Case | Classical solver | Network, CPU | Network, GPU |
|---|---|---|---|
| Case-1A (one dimension) | 8 ms | 6 ms | 3 ms |
| Case-2B (two dimensions) | 301 ms | 1,542 ms | 896 ms |

In 32-bit precision the README records 0.15 s on the GPU and 0.74 s on the CPU for Case-2B, against 0.36 s for the solver. Training that network took 252 s.

So the GPU clearly helps the network. Once trained, a network can be quicker than the solver (Case-1A, and Case-2B in 32-bit on the GPU), but the solver is more accurate and needs no training, so for one single problem it is the better tool. The cloud API answered in 0.9 s.

## Findings

None found.

## Evidence and limits

Work of 26 December 2026, on the branch `fix/engineering-excellence`, starting from commit `c0e28b0` and checked at `abf3b99`. Nothing was deployed. Times come from one Windows laptop and vary between runs.
