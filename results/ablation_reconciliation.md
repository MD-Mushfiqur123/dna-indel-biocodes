# Ablation reconciliation

The official records come from `results/ablation_summary.csv` and `data/codebooks.csv`. The controlled A5/A7/A8 profiles declare `max_run=3`. The n=8/n=10 remediation used seeds 101, 202, and 303. The affected n=12 profiles used seed 101 with a 90-second limit. Every row in `results/ablation_summary.csv` records `seeds` and `time_limit_sec`. No temporary `/tmp` artifact is promoted.

| id | n | metric | GC | max_run | stem | loop | no_pal4 | boundary | seeds | V | C | official SHA-256 | byte-identical checkpoint(s) |
|:---|---:|:---|:---|---:|:---:|:---:|:---:|:---:|:---|---:|---:|:---|:---|
| A0_unconstrained_n8 | 8 | indel | 0-100 | 8 | 0 | 2 | 0 | 0 | 101 | 65536 | 2005 | `39b19289852cbe152664f8c1f42746ad6a7ab6afbd09552eff41d10691d3b65d` | ablation_A0_unconstrained_n8_seed101.txt |
| A1_gc_n8 | 8 | indel | 45-55 | 8 | 0 | 2 | 0 | 0 | 101;202;303 | 17920 | 1018 | `2308fa0784b219f0b38688162c99ace53c1865716cf2673bf45cdc2ea27b6f93` | ablation_A1_gc_n8_seed303.txt |
| A2_gc_hp_n8 | 8 | indel | 45-55 | 3 | 0 | 2 | 0 | 0 | 101;202;303 | 17608 | 1015 | `09b9859d3accfa73a4f559ebf7e220fcb5f92b0ef978a06359a8e399e1d351ff` | ablation_A2_gc_hp_n8_seed202.txt |
| A3_long_stem_n8 | 8 | indel | 45-55 | 3 | 4 | 2 | 0 | 0 | 101;202;303 | 17608 | 1015 | `09b9859d3accfa73a4f559ebf7e220fcb5f92b0ef978a06359a8e399e1d351ff` | ablation_A3_long_stem_n8_seed202.txt |
| A5_relaxed_gc_n8 | 8 | indel | 40-60 | 3 | 3 | 2 | 0 | 0 | 101;202;303 | 17416 | 1006 | `ee398e7a56adf1cf810df7e657e90a2a96931d0e9acafe060e46d46f4d128b93` | ablation_A5_relaxed_gc_n8_seed303.txt |
| A6_run2_n8 | 8 | indel | 45-55 | 2 | 3 | 2 | 0 | 0 | 101;202;303 | 14536 | 868 | `0bf359cc2691cea6c6160043319259e36bf428ea3fc80bed9b23c593f0c5bbda` | ablation_A6_run2_n8_seed303.txt |
| A7_no_pal4_n8 | 8 | indel | 45-55 | 3 | 3 | 2 | 1 | 0 | 101;202;303 | 13424 | 908 | `bacb2e22c42015358aef24449103aae6b7522334423c6601ca39fc55ad821550` | ablation_A7_no_pal4_n8_seed202.txt |
| A8_boundary_n8 | 8 | indel | 45-55 | 3 | 3 | 2 | 0 | 1 | 101;202;303 | 10896 | 696 | `712052c9be20615ac856c5c6c8e794edf8e0996d56676f102c579af1e13d2b82` | ablation_A8_boundary_n8_seed202.txt |
| A9_edit_n8 | 8 | edit | 45-55 | 3 | 3 | 2 | 0 | 0 | 101 | 17416 | 618 | `d3455fdabb7b7f4eff539e75d1b9f8abbb1b87c19feafb149320ed407536917c` | ablation_A9_edit_n8_seed101.txt |
| A0_unconstrained_n10 | 10 | indel | 0-100 | 10 | 0 | 2 | 0 | 0 | 101 | 1048576 | 23829 | `28a4c80eec1e1b38974f696117f27f61a965a5d5888a0c9c57e2ba584931215d` | ablation_A0_unconstrained_n10_seed101.txt |
| A1_gc_n10 | 10 | indel | 45-55 | 10 | 0 | 2 | 0 | 0 | 101;202;303 | 258048 | 10743 | `6ccf1e7fbbd3df976c23dfdd09f08d829ad7b693a8795ca2a730d95686582e11` | ablation_A1_gc_n10_seed202.txt |
| A2_gc_hp_n10 | 10 | indel | 45-55 | 3 | 0 | 2 | 0 | 0 | 101;202;303 | 248360 | 10375 | `df48c84f0deaaf7d89a2bc34ddf6653e40e6919f5ddf7e392c7b1fa247f5d4a9` | ablation_A2_gc_hp_n10_seed101.txt |
| A3_long_stem_n10 | 10 | indel | 45-55 | 3 | 4 | 2 | 0 | 0 | 101;202;303 | 247592 | 10363 | `65cb7132d1220ab391cc3c24b22d3149f219f018334608450088eb27baa37b14` | ablation_A3_long_stem_n10_seed303.txt |
| A5_relaxed_gc_n10 | 10 | indel | 40-60 | 3 | 3 | 2 | 0 | 0 | 101;202;303 | 605408 | 16841 | `9f2a7918d99899862a91158a22250f4bdfc5f13722c444e0209f65ce901939f0` | ablation_A5_relaxed_gc_n10_seed202.txt |
| A6_run2_n10 | 10 | indel | 45-55 | 2 | 3 | 2 | 0 | 0 | 101;202;303 | 176640 | 8006 | `eeb69ec8cf54e7cf5eb3036f487ca9585004ea1fee8d70d7d2dc87622d25ebfe` | ablation_A6_run2_n10_seed202.txt |
| A7_no_pal4_n10 | 10 | indel | 45-55 | 3 | 3 | 2 | 1 | 0 | 101;202;303 | 158040 | 8404 | `832f3d4ce8a874cbe7d1acdea5eca21a464766478d58405fccd9ff4d0c9a7235` | ablation_A7_no_pal4_n10_seed101.txt |
| A8_boundary_n10 | 10 | indel | 45-55 | 3 | 3 | 2 | 0 | 1 | 101;202;303 | 141712 | 6705 | `6e105450b28305d0e0d85a5bf60e9fcf2885b525f19732d8837473a69d760628` | ablation_A8_boundary_n10_seed303.txt |
| A9_edit_n10 | 10 | edit | 45-55 | 3 | 3 | 2 | 0 | 0 | 101 | 231176 | 6058 | `3766932dbc58990fe42361f15c05d20caddf867d63e4cf6d8c9dececca3aeb7f` | ablation_A9_edit_n10_seed101.txt |
| A6_run2_n12 | 12 | indel | 45-55 | 2 | 3 | 2 | 0 | 0 | 101 | 2075216 | 76620 | `5ae17298d8dfcb202c279ba53f778e20e6d3710bc77e429e80cd1baf07cf5f4d` | ablation_A6_run2_n12_seed101.txt |
| A8_boundary_n12 | 12 | indel | 45-55 | 3 | 3 | 2 | 0 | 1 | 101 | 1799504 | 68629 | `ece4b52be470037a02ea9f9e81365da082a44bf4b6e8b420dd29a51eafc43640` | ablation_A8_boundary_n12_seed101.txt |
| A10_random_n10 | 10 | indel | 45-55 | 3 | 3 | 2 | 0 | 0 | 101 | 231176 | 8088 | `38edbaf00d8ad6c7adddd024a60e5f235ddac390570cbdd28ed9afc32b075000` | ablation_A10_random_n10_seed101.txt |
| A10_runaware_n10 | 10 | indel | 45-55 | 3 | 3 | 2 | 0 | 0 | 101 | 231176 | 9185 | `20c25cbc894077ff183023ae4d7a922027924410aac59f4133b511ab322f2f99` | ablation_A10_runaware_n10_seed101.txt |
| A10_random_n12 | 12 | indel | 45-55 | 3 | 3 | 2 | 0 | 0 | 101 | 2976672 | 84128 | `4414ffe79897ad4bff4036171d1fd2a649a7f83687f0618a783e2ca00a6dc668` | ablation_A10_random_n12_seed101.txt |
| A10_runaware_n12 | 12 | indel | 45-55 | 3 | 3 | 2 | 0 | 0 | 101 | 2976672 | 96256 | `0400d074290d77d8b151e6b98af88722006884a715748d7c4f4a85dcd829fb4a` | ablation_A10_runaware_n12_seed101.txt |
| A0_unconstrained_n12 | 12 | indel | 0-100 | 12 | 0 | 2 | 0 | 0 | 101 | 16777216 | 297166 | `35c204a805bc3b710c0b77379a88ab055ad39e4b23e168295aeff7e3a6d69c44` | ablation_A0_unconstrained_n12_seed101.txt |
| A1_gc_n12 | 12 | indel | 45-55 | 12 | 0 | 2 | 0 | 0 | 101 | 3784704 | 121866 | `793a0d5df716e4c31ec13f72643a11ae3b87e9e40c77fd66bc782631351ef9fd` | ablation_A1_gc_n12_seed101.txt |
| A2_gc_hp_n12 | 12 | indel | 45-55 | 3 | 0 | 2 | 0 | 0 | 101 | 3563392 | 115269 | `f4e2ad6ad6983943331d17bcfc4a42c016c98f0e356be584d41b06d45f17365c` | ablation_A2_gc_hp_n12_seed101.txt |
| A3_long_stem_n12 | 12 | indel | 45-55 | 3 | 4 | 2 | 0 | 0 | 101 | 3500120 | 114821 | `a055eb26fab2fddd78b234716ac5baf7ac22e903db63af89011828a2aeda0e7e` | ablation_A3_long_stem_n12_seed101.txt |
| A5_relaxed_gc_n12 | 12 | indel | 40-60 | 3 | 3 | 2 | 0 | 0 | 101 | 7925072 | 182099 | `8aa9fcc39ab5e184ae3d16e71f42b8f2945dbbbd2b6e444270f0dea461e69f87` | ablation_A5_relaxed_gc_n12_seed101.txt |
| A7_no_pal4_n12 | 12 | indel | 45-55 | 3 | 3 | 2 | 1 | 0 | 101 | 1795728 | 79319 | `463027f221e9f6450407136ed359197b748c25219351cdc3011b23737b151fcb` | ablation_A7_no_pal4_n12_seed101.txt |

## Verification and scope

`results/verification_report.txt` records `SUMMARY pass=42 fail=0 total=42`. The checkpoint relationships above are byte comparisons, not inferred substitutions. The refreshed n=8 primary and A5 official artifacts are byte-identical, with `V=17416` and SHA-256 `ee398e7a56adf1cf810df7e657e90a2a96931d0e9acafe060e46d46f4d128b93`. A4 used five seeds and A5 used three seeds, all at 20 seconds.

Every artifact receives an exact deletion-ball ownership/disjointness check. Large-codebook DP and cross-hybridization checks retain their declared sampled modes where applicable. A9 n=8 uses `exact_radius_one_edit_ball+exhaustive_DP`. A9 n=10 uses `exact_radius_one_edit_ball+sampled_DP` with 50,000 pairs and minimum sampled edit distance 3. The separate A9 n=12 deep artifact has the same sampled-DP mode and minimum sampled edit distance 3.

The standard manifest and ablation artifacts declare `no_pal6=0`. Separate deep A11 n=8/10/12 artifacts were run with `no_pal6=1` and passed their declared checks. Synthetic channels and structural hairpin and cross-hybridization proxies are not wet-lab validation. The exact monotonicity output is in `results/ablation_monotonicity.txt` (`SUMMARY failures=0`); the A4/A5 universe and hash evidence is in `results/n8_a4_a5_relationship.txt`.
