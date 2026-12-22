# Extended synthetic-channel and payload evaluation

The extended run has 40 channel rows and 9 payload frame rows. Each payload frame contains 1024 payload bytes, 1034 frame bytes, and 920 strands, with 500 trials per payload point. The 30 indel-decoder rows use `[5000]` trials. The 10 full-edit radius-one decoder diagnostics use `[250]` trials and do not claim t=2 full-edit correction. All 9 synthetic payload points use 500 trials per point.

Every channel is a synthetic parametric model, and every run uses exact seed `20261220`. Exact radius decoding is used unless the separate small-codebook nearest-neighbor check is explicitly named.

The nearest-neighbor check passed: 352 single-error received words from eight codewords in the 128-codeword subset. The t=2 codebooks use pure-indel radius-two decoding. The separate edit-decoder rows use radius one and are not t=2 full-edit guarantees.

Thermodynamics: `NOT_AVAILABLE_NO_THERMODYNAMIC_FOLDING`.

See `simulation_full_summary.csv` and `payload_simulation_summary.csv` for exact outcome counts and Wilson intervals. A frame becomes an erasure if any strand cannot be decoded into the framing prefix. No outer erasure-correcting code is claimed. Payload BER counts erasures as one and silent body mismatches by byte difference. No wet-lab performance claim is made.
