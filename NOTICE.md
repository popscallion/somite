# Notice

Somite is a modified version of **Delta Omega** by unspecworks (https://github.com/unspecworks/delta-omega),
licensed under the CERN Open Hardware Licence Version 2 – Weakly Reciprocal (CERN-OHL-W-2.0). This repository keeps
Delta Omega's history up to commit `ddba616` (2025-12-05) and its licence ([`LICENSE.md`](LICENSE.md)).

## Modifications

| Date | Change |
|---|---|
| 2026-11-09 | Repository started from Delta Omega `ddba616`. No design files changed yet. |
| 2026-11-09 | Added `generator/`: rebuilds a half from a column-stagger preset, reusing Delta Omega's switch, controller, reset and battery-pad footprints. Each key's diode becomes a separate SOD-123 part; an 18th key (an inboard thumb key) gets its own column; a Hall-effect sensor replaces the power switch. |
