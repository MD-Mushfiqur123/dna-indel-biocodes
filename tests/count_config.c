#include "dna_core.h"

int main(int argc, char **argv) {
    DnaConfig cfg;
    uint64_t z, total, count = 0;
    if (argc != 11) return 2;
    memset(&cfg, 0, sizeof(cfg));
    cfg.n = atoi(argv[1]); cfg.t = 1; cfg.gc_mode = atoi(argv[2]);
    cfg.gc_min_pct = atoi(argv[3]); cfg.gc_max_pct = atoi(argv[4]);
    cfg.max_run = atoi(argv[5]); cfg.hairpin_stem = atoi(argv[6]);
    cfg.hairpin_loop = atoi(argv[7]); cfg.no_pal4 = atoi(argv[8]);
    cfg.no_pal6 = atoi(argv[9]); cfg.boundary_run = atoi(argv[10]);
    total = UINT64_C(1) << (2 * cfg.n);
    for (z = 0; z < total; ++z)
        if (dna_passes_config_enc((uint32_t)z, &cfg)) ++count;
    printf("%llu\n", (unsigned long long)count);
    return 0;
}
