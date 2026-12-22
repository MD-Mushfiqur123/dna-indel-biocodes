#define _POSIX_C_SOURCE 200809L
#include "dna_core.h"
#include <limits.h>
#include <unistd.h>

#define MEMORY_CEILING (size_t)1234803097ULL

static uint64_t mem_available(void) {
    FILE *f = fopen("/proc/meminfo", "r");
    char line[256];
    unsigned long long kb;
    if (f == NULL) return UINT64_MAX;
    while (fgets(line, sizeof(line), f) != NULL) {
        if (sscanf(line, "MemAvailable: %llu kB", &kb) == 1) {
            fclose(f);
            return (uint64_t)kb * 1024ULL;
        }
    }
    fclose(f);
    return UINT64_MAX;
}

static void *xalloc(size_t count, size_t size, int clear) {
    size_t bytes;
    void *p;
    uint64_t available;
    if (count == 0) count = 1;
    if (size && count > SIZE_MAX / size) {
        fprintf(stderr, "ERROR: allocation size overflow\n"); exit(2);
    }
    bytes = count * size;
    if (bytes > MEMORY_CEILING) {
        fprintf(stderr, "ERROR: allocation exceeds hard ceiling: %zu\n", bytes); exit(2);
    }
    available = mem_available();
    if (available != UINT64_MAX && bytes + 64U * 1024U * 1024U > available) {
        fprintf(stderr, "ERROR: insufficient MemAvailable for %zu bytes\n", bytes); exit(2);
    }
    p = clear ? calloc(count, size) : malloc(bytes);
    if (p == NULL) { fprintf(stderr, "ERROR: allocation failed\n"); exit(2); }
    return p;
}

static uint32_t pow4u(int e) {
    assert(e >= 0 && e <= 15);
    return 1U << (2 * e);
}

static int gc_ok(uint32_t x, const DnaConfig *cfg) {
    int gc = (int)dna_gc_count_enc(x, cfg->n);
    if (cfg->gc_mode == 1) return gc >= cfg->n / 2 && gc <= (cfg->n + 1) / 2;
    return 100 * gc >= cfg->gc_min_pct * cfg->n &&
           100 * gc <= cfg->gc_max_pct * cfg->n;
}

static int hp_ok(uint32_t x, const DnaConfig *cfg) {
    return cfg->max_run <= 0 || (int)dna_max_run_enc(x, cfg->n) <= cfg->max_run;
}

static double median_from_hist(const uint64_t *hist, size_t count) {
    size_t i, left = (count - 1) / 2, right = count / 2;
    size_t cumulative = 0;
    long long a = -1, b = -1;
    for (i = 0; i <= DNA_MAX_BALL; ++i) {
        cumulative += hist[i];
        if (a < 0 && cumulative > left) a = (long long)i;
        if (b < 0 && cumulative > right) { b = (long long)i; break; }
    }
    return ((double)a + (double)b) / 2.0;
}

static int write_sorted_codebook(const char *path, const uint32_t *v,
                                 const uint32_t *indices, size_t count, int n) {
    DnaItem *items = (DnaItem *)xalloc(count, sizeof(*items), 0);
    char tmp[4096];
    FILE *f;
    size_t i;
    int ok = 1;
    for (i = 0; i < count; ++i) {
        items[i].enc = v[indices[i]];
        items[i].key = dna_lex_key(items[i].enc, n);
    }
    qsort(items, count, sizeof(*items), dna_item_compare);
    if (snprintf(tmp, sizeof(tmp), "%s.tmp", path) >= (int)sizeof(tmp)) {
        free(items); return 0;
    }
    f = fopen(tmp, "wb");
    if (f == NULL) { free(items); return 0; }
    for (i = 0; i < count; ++i) {
        char strand[DNA_MAX_N + 1];
        dna_decode(items[i].enc, n, strand);
        if (fprintf(f, "%s\n", strand) < 0) { ok = 0; break; }
    }
    if (fflush(f) != 0 || fsync(fileno(f)) != 0) ok = 0;
    if (fclose(f) != 0) ok = 0;
    if (ok && rename(tmp, path) != 0) ok = 0;
    if (!ok) remove(tmp);
    free(items);
    return ok;
}

static void compute_one(FILE *stats, FILE *cert, FILE *classes_csv,
                        int n, int t, int gc_mode, const char *label) {
    DnaConfig cfg;
    uint64_t total = UINT64_C(1) << (2 * n), z;
    uint64_t after_gc = 0, after_hp = 0, valid = 0;
    uint32_t *v, *indices = NULL;
    uint16_t *ball_size;
    uint8_t *union_mark;
    uint64_t *hist = (uint64_t *)calloc(DNA_MAX_BALL + 1, sizeof(*hist));
    uint64_t union_count = 0, sum_ball = 0, sumsq_ball = 0;
    uint64_t target_union[16] = {0}, source_count[16] = {0};
    int min_ball_gc[16], class_count = n * 4;
    uint32_t *class_sizes = (uint32_t *)calloc((size_t)class_count, sizeof(*class_sizes));
    size_t nv = 0, k = 0, i;
    int min_ball = INT_MAX, max_ball = 0, best_class = 0;
    double mean, stddev, median;
    uint64_t u_vol, u_gc = 0;
    char baseline_path[4096];
    if (hist == NULL || class_sizes == NULL) { fprintf(stderr, "ERROR: calloc failed\n"); exit(2); }
    memset(&cfg, 0, sizeof(cfg));
    cfg.n = n; cfg.t = t; cfg.gc_mode = gc_mode;
    cfg.gc_min_pct = 45; cfg.gc_max_pct = 55; cfg.max_run = 3;
    cfg.hairpin_stem = 3; cfg.hairpin_loop = 2;
    for (i = 0; i < 16; ++i) min_ball_gc[i] = INT_MAX;
    for (z = 0; z < total; ++z) {
        uint32_t x = (uint32_t)z;
        int g = gc_ok(x, &cfg);
        if (!g) continue;
        ++after_gc;
        if (!hp_ok(x, &cfg)) continue;
        ++after_hp;
        if (dna_passes_config_enc(x, &cfg)) ++valid;
    }
    fprintf(stats, "%d,%d,indel,%s,45,55,3,3,2,%llu,%llu,%llu,%llu,", n, t,
            gc_mode ? "bal45" : "strict", (unsigned long long)total,
            (unsigned long long)after_gc, (unsigned long long)after_hp,
            (unsigned long long)valid);
    if (valid == 0) {
        fprintf(stats, "EMPTY,EMPTY,EMPTY,EMPTY,EMPTY,EMPTY,EMPTY,EMPTY,NOT_APPLICABLE\n");
        fprintf(cert, "%d,%d,%s,uniform_constant_exact,EMPTY,EMPTY,EMPTY,EMPTY,EMPTY,EMPTY,EMPTY_UNIVERSE\n",
                n, t, label);
        printf("n=%d t=%d label=%s: EMPTY FEASIBLE UNIVERSE\n", n, t, label);
        free(hist); free(class_sizes);
        return;
    }
    nv = (size_t)valid;
    v = (uint32_t *)xalloc(nv, sizeof(*v), 0);
    ball_size = (uint16_t *)xalloc(nv, sizeof(*ball_size), 0);
    indices = (uint32_t *)xalloc(nv, sizeof(*indices), 0);
    union_mark = (uint8_t *)xalloc(pow4u(n - t), sizeof(*union_mark), 1);
    for (z = 0; z < total; ++z) {
        uint32_t x = (uint32_t)z;
        uint32_t ball[DNA_MAX_BALL];
        int bc, j;
        if (!dna_passes_config_enc(x, &cfg)) continue;
        bc = dna_deletion_ball_enc(x, n, t, ball);
        if (bc <= 0 || bc > DNA_MAX_BALL) { fprintf(stderr, "ERROR: bad ball\n"); exit(2); }
        v[k] = x;
        ball_size[k] = (uint16_t)bc;
        ++hist[bc];
        sum_ball += (uint64_t)bc;
        sumsq_ball += (uint64_t)bc * (uint64_t)bc;
        if (bc < min_ball) min_ball = bc;
        if (bc > max_ball) max_ball = bc;
        {
            int gc = (int)dna_gc_count_enc(x, n);
            ++source_count[gc];
            if (bc < min_ball_gc[gc]) min_ball_gc[gc] = bc;
        }
        if (t == 1) {
            int a, b;
            dna_tenengolts_params_enc(x, n, &a, &b);
            ++class_sizes[(size_t)a * 4 + (size_t)b];
        }
        for (j = 0; j < bc; ++j) {
            int gc_y;
            if (!union_mark[ball[j]]) {
                union_mark[ball[j]] = 1;
                ++union_count;
                gc_y = (int)dna_gc_count_enc(ball[j], n - t);
                ++target_union[gc_y];
            }
        }
        ++k;
    }
    if (k != nv) { fprintf(stderr, "ERROR: enumeration mismatch\n"); exit(2); }
    mean = (double)sum_ball / (double)nv;
    stddev = sqrt((double)sumsq_ball / (double)nv - mean * mean);
    if (stddev < 0.0 && stddev > -1e-9) stddev = 0.0;
    median = median_from_hist(hist, nv);
    u_vol = union_count / (uint64_t)min_ball;
    for (i = 0; i < 16; ++i) {
        int g;
        if (source_count[i] == 0) continue;
        {
            uint64_t window = 0, bound;
            int lo = (int)i - t; if (lo < 0) lo = 0;
            int hi = (int)i; if (hi > n - t) hi = n - t;
            for (g = lo; g <= hi; ++g) window += target_union[g];
            bound = window / (uint64_t)min_ball_gc[i];
            u_gc += bound;
            fprintf(cert, "%d,%d,%s_gc%d,gc_stratified_uniform_exact,%llu,%d,1,%d,%.12f,%llu,PASS\n",
                    n, t, label, (int)i, (unsigned long long)window,
                    min_ball_gc[i], min_ball_gc[i],
                    (double)window / (double)min_ball_gc[i],
                    (unsigned long long)bound);
        }
    }
    fprintf(stats,
            "%llu,%d,%.12f,%.12f,%d,%.12f,%llu,%llu,",
            (unsigned long long)union_count, min_ball, mean, median, max_ball,
            stddev, (unsigned long long)u_vol, (unsigned long long)u_gc);
    if (t == 1) {
        size_t c;
        uint32_t *class_indices = (uint32_t *)xalloc(nv, sizeof(*class_indices), 0);
        size_t class_total = 0;
        for (c = 0; c < (size_t)class_count; ++c) {
            if (class_sizes[c] > class_sizes[best_class]) best_class = (int)c;
        }
        for (i = 0; i < nv; ++i) {
            int a, b;
            dna_tenengolts_params_enc(v[i], n, &a, &b);
            if ((size_t)a * 4 + (size_t)b == (size_t)best_class)
                class_indices[class_total++] = (uint32_t)i;
        }
        if (snprintf(baseline_path, sizeof(baseline_path),
                     "data/baselines/tenengolts_n%d_t1_%s.txt", n, label) >=
            (int)sizeof(baseline_path)) { fprintf(stderr, "ERROR: path too long\n"); exit(2); }
        if (!write_sorted_codebook(baseline_path, v, class_indices, class_total, n)) {
            fprintf(stderr, "ERROR: could not write Tenengolts baseline\n"); exit(2);
        }
        fprintf(stats, "%zu\n", class_total);
        for (c = 0; c < (size_t)class_count; ++c) {
            fprintf(classes_csv, "%d,%d,%d,%u\n", n, (int)(c / 4), (int)(c % 4), class_sizes[c]);
        }
        free(class_indices);
    } else {
        fprintf(stats, "NOT_APPLICABLE\n");
    }
    fprintf(cert, "%d,%d,%s,uniform_constant_exact,%llu,%d,1,%d,%.12f,%llu,%s\n",
            n, t, label, (unsigned long long)union_count, min_ball, min_ball,
            (double)union_count / (double)min_ball, (unsigned long long)u_vol, "PASS");
    fprintf(cert, "%d,%d,%s,gc_stratified_sum_of_exact_rows,%llu,0,0,1,%.12f,%llu,PASS_SUM_OF_ROWS\n",
            n, t, label, (unsigned long long)union_count,
            (double)u_gc, (unsigned long long)u_gc);
    printf("n=%d t=%d label=%s V=%zu Y=%llu ball[min=%d max=%d mean=%.3f] "
           "U_vol=%llu U_gc=%llu Tenengolts=%s RSS=%.1fMiB\n",
           n, t, label, nv, (unsigned long long)union_count, min_ball, max_ball,
           mean, (unsigned long long)u_vol, (unsigned long long)u_gc,
           t == 1 ? "computed" : "N/A", dna_peak_rss_mb());
    free(v); free(ball_size); free(indices); free(union_mark);
}

int main(void) {
    FILE *stats = fopen("results/search_space_stats.csv", "w");
    FILE *cert = fopen("results/upper_bounds_cert.csv", "w");
    FILE *classes = fopen("data/baselines/tenengolts_classes.csv", "w");
    if (stats == NULL || cert == NULL || classes == NULL) {
        fprintf(stderr, "ERROR: cannot open results files\n"); return 2;
    }
    fprintf(stats, "n,t,metric,gc_mode,gc_min_pct,gc_max_pct,max_run,hairpin_stem,hairpin_loop,total_4n,after_gc,after_gc_hp,after_all_V,union_Y,ball_min,ball_mean,ball_median,ball_max,ball_std,U_vol,U_gc_stratified,tenengolts_size\n");
    fprintf(cert, "n,t,label,certificate,ground_universe,min_ball,weight_num,weight_den,weight_total_real,bound_floor,status\n");
    fprintf(classes, "n,a,b,class_size\n");
    compute_one(stats, cert, classes, 8, 1, 0, "strict");
    compute_one(stats, cert, classes, 9, 1, 0, "strict_empty");
    compute_one(stats, cert, classes, 9, 1, 1, "bal45");
    compute_one(stats, cert, classes, 10, 1, 0, "strict");
    compute_one(stats, cert, classes, 11, 1, 0, "strict");
    compute_one(stats, cert, classes, 12, 1, 0, "strict");
    compute_one(stats, cert, classes, 10, 2, 0, "strict");
    compute_one(stats, cert, classes, 12, 2, 0, "strict");
    fclose(stats); fclose(cert); fclose(classes);
    return 0;
}
