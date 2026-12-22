# Synthetic DNA-storage channel pilot

The pilot uses up to 20000 trials per measured point. `SIM_TRIALS` overrides that budget, and the t=2 configuration uses half the count. Exact per-row counts are in the CSV. Every run uses exact seed `20261220`; the seed column records each call. These channels are synthetic parametric models, not empirical wet-lab sequencing data.

BER counts erasures as worst-case bit errors. FER includes corrected failures, declared erasures, and silent misdecodes. Wilson 95% CIs apply to FER. Exact radius decoding declares ambiguity as erasure.

Noiseless payload/CRC round-trip: PASS (1024 payload bytes, 920 strands, 9 bits/strand). Single-error pure-indel sanity check: PASS (704 received words, 0 failures).

## Channel definitions

`symmetric_indel` splits per-base deletion and insertion events equally. `mixed_proxy` assigns 40% deletion, 30% insertion, and 30% substitution of total p, and uses the full-edit radius-one decoder. `homopolymer_biased` multiplies indel probability by 2 for run length 2 and by 4 for run length at least 3, capped at one. The matched random control codebooks use the same exact seed. They are synthetic controls, not published baseline codebooks.

## Deferred and limited scope

The pilot does not claim full standard sweeps beyond the measured grid, full nearest-neighbor decoding outside the declared radius, or empirical Nanopore or Illumina traces. The `proposed_n10_t2/mixed_proxy` full-edit `t>1` Monte Carlo evaluation is deferred. Separate bounded n=12 and noisy-payload experiments are recorded in `simulation_full_report.md`.
