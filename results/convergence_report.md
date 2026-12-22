# Bounded search convergence diagnostic

This diagnostic covers a separate n=12, t=1 strict profile. It is not a manifest codebook or an exact-optimality claim.

The run saved 12 progress samples and reached an incumbent size of 106137. Maximum sampled peak RSS was 74.441 MiB. Independent diagnostic verification passed; `convergence_verification.txt` records the declared DP mode and SHA-256.

Run `make convergence` (default 10 seconds, maximum 30 seconds), then `make figures-regenerated` to write a separate comparison copy. The final audit checks the canonical and regenerated SVG sets.
