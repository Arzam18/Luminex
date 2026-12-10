# Luminex 6.7.0 Android ARM64 verification

## Source and build checks completed locally

- Clean CMake configure and host Release build: passed (GCC, x86-64-v3).
- Host UCI handshake: `uciok` and `readyok` observed.
- Host bench: passed in the prior local run (`Nodes searched` output present).
- Android stack audit using compiler-generated GCC 14 `.su` data: passed.
- Python stack audit script byte-compilation: passed.
- Workflow YAML parsed; all embedded `run:` scripts passed `bash -n`.
- AArch64 baseline NEON code-generation probe: passed; generated SMULL and
  SADALP operations.
- AArch64 DotProd code-generation probe: passed; generated SDOT.
- CMake source changes preserve Apple Silicon and x86 default march logic.

## Stack audit

Compiler-generated stack records for `src/search.cpp`:

| Frame | Bytes |
|---|---:|
| qsearch | 8,424 |
| search_worker | 5,760 |
| search_worker lambda | 224 |
| `luminex::search` entry frame | 226,400 |

The audit uses the maximum recursive frame (8,424 bytes), `MAX_PLY=246` plus
six safety frames, the search entry frame, a 256 KiB allowance for by-value
Position/call-chain storage, and 1 MiB of other stack headroom. The resulting
conservative estimate is 3,659,968 bytes, below the Android worker stack of
8,388,608 bytes (8 MiB).

This is a compiler `.su`-based estimate, not a physical-device stack watermark.
A long/deep Android search test is still required.

## NNUE network

The source pins `luminex_gen768u_01q_i8.nnue` in `.github/scripts/ci.sh` with
SHA-256:

`842bc7d242fe470bdae7d47bbad938594321160ae061880210a7c12bc17825c4`

The network was not present in the uploaded source archive. Network download
from the local environment failed because DNS access was unavailable. The
workflow fetches it using the upstream CI script and verifies its SHA-256
before embedding it. No placeholder or fake network is included in the source
archives.

## Not yet verified

- Full Android NDK r27c cross-build of the complete engine.
- Real network embedding in the Android executables.
- Final Android ELF interpreter, shared-library and 16 KiB segment checks.
- Full linked-binary NEON/SDOT disassembly checks.
- DroidFish UCI/NNUE runtime and engine-strength/performance tests.

The isolated AArch64 intrinsic probes validate instruction generation only;
they are not a substitute for the full Android cross-build.
