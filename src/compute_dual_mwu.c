#define _POSIX_C_SOURCE 200809L
#include "dna_core.h"
#include <errno.h>
#include <limits.h>
#include <unistd.h>

/* Heuristic multiplicative-weight search followed by exact integer
 * certification.  No floating-point value is trusted by the verifier.
 */
#define MWU_MEMORY_CEILING (size_t)(700U * 1024U * 1024U)
#define MWU_SAFETY_MARGIN (size_t)(64U * 1024U * 1024U)
#define DEFAULT_SCALE UINT64_C(1000000)

typedef struct {
    DnaConfig cfg;
    uint32_t *v;
    uint16_t *ball_size;
    size_t nv;
    uint64_t ysize;
    uint64_t union_count;
    uint8_t *union_mark;
    uint32_t *deg;
    double *w;
    double *best_w;
    double *loads;
    double *acc;
    uint64_t *W;
    uint64_t scale;
    uint64_t sum_W;
    uint64_t u_dual;
    uint64_t u_trivial;
    int min_ball;
    int max_deg;
    int timed_out;
    int heuristic_timed_out;
    int certification_timed_out;
    double start_time;
    double time_limit;
    double certification_grace;
    double best_ratio;
    double eta;
    double delta;
    int best_iter;
} Dual;

static double wall_seconds(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) == 0)
        return (double)ts.tv_sec + (double)ts.tv_nsec / 1000000000.0;
    return (double)time(NULL);
}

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
        fprintf(stderr, "ERROR: allocation overflow\n"); exit(2);
    }
    bytes = count * size;
    if (bytes > MWU_MEMORY_CEILING) {
        fprintf(stderr, "ERROR: allocation exceeds 700 MiB CSR/working-set guard: %zu\n", bytes);
        exit(2);
    }
    available = mem_available();
    if (available != UINT64_MAX && (uint64_t)bytes + MWU_SAFETY_MARGIN > available) {
        fprintf(stderr, "ERROR: insufficient MemAvailable for %zu bytes\n", bytes);
        exit(2);
    }
    p = clear ? calloc(count, size) : malloc(bytes);
    if (p == NULL) { fprintf(stderr, "ERROR: allocation failed for %zu bytes\n", bytes); exit(2); }
    return p;
}

static uint64_t pow4u(int e) {
    assert(e >= 0 && e <= 15);
    return UINT64_C(1) << (2 * e);
}

static int expired(Dual *d) {
    if (d->time_limit > 0 && wall_seconds() - d->start_time >= d->time_limit) {
        d->timed_out = 1;
        return 1;
    }
    return 0;
}

static int make_ball(Dual *d, uint32_t x, uint32_t *ball) {
    int count = dna_deletion_ball_enc(x, d->cfg.n, d->cfg.t, ball);
    if (count <= 0 || count > DNA_MAX_BALL) {
        fprintf(stderr, "ERROR: invalid deletion ball n=%d t=%d count=%d\n",
                d->cfg.n, d->cfg.t, count);
        exit(2);
    }
    return count;
}

static void compute_loads(Dual *d, const double *weights) {
    size_t i;
    for (i = 0; i < d->nv; ++i) {
        uint32_t ball[DNA_MAX_BALL];
        int count = make_ball(d, d->v[i], ball), j;
        double load = 0.0;
        for (j = 0; j < count; ++j) load += weights[ball[j]];
        d->loads[i] = load;
        if ((i & 4095U) == 0 && expired(d)) return;
    }
}

static double minimum_load(Dual *d, const double *weights) {
    size_t i;
    double minimum = INFINITY;
    for (i = 0; i < d->nv; ++i) {
        uint32_t ball[DNA_MAX_BALL];
        int count = make_ball(d, d->v[i], ball), j;
        double load = 0.0;
        for (j = 0; j < count; ++j) load += weights[ball[j]];
        if (load < minimum) minimum = load;
        if ((i & 4095U) == 0 && expired(d)) return minimum;
    }
    return minimum;
}

/* Convert floating heuristic weights to integers and prove every load. */
static int exact_candidate(Dual *d, const double *weights, uint64_t scale) {
    size_t i;
    double minimum = minimum_load(d, weights);
    uint64_t y;
    d->scale = scale;
    if (!(minimum > 0.0) || !isfinite(minimum) || d->timed_out || scale == 0) return 0;
    for (y = 0; y < d->ysize; ++y) {
        double scaled;
        if (!d->union_mark[y]) { d->W[y] = 0; continue; }
        scaled = weights[y] * (double)scale / minimum;
        if (!isfinite(scaled) || scaled < 0.0 || scaled > (double)UINT64_MAX - 1.0) return 0;
        d->W[y] = (uint64_t)ceil(scaled);
    }
    d->sum_W = 0;
    for (y = 0; y < d->ysize; ++y) {
        if (UINT64_MAX - d->sum_W < d->W[y]) return 0;
        d->sum_W += d->W[y];
    }
    for (i = 0; i < d->nv; ++i) {
        uint32_t ball[DNA_MAX_BALL];
        int count = make_ball(d, d->v[i], ball), j;
        uint64_t load = 0;
        for (j = 0; j < count; ++j) {
            uint64_t value = d->W[ball[j]];
            if (UINT64_MAX - load < value) return 0;
            load += value;
        }
        if (load < scale) return 0;
        if ((i & 4095U) == 0 && expired(d)) return 0;
    }
    d->u_dual = d->sum_W / scale;
    return 1;
}

/* Constant weights 1/min_ball are always a feasible dual construction. */
static int uniform_candidate(Dual *d) {
    uint64_t y, scale = (uint64_t)d->min_ball * DEFAULT_SCALE;
    uint64_t weight = DEFAULT_SCALE;
    size_t i;
    d->scale = scale;
    d->sum_W = 0;
    for (y = 0; y < d->ysize; ++y) {
        d->W[y] = d->union_mark[y] ? weight : 0;
        if (UINT64_MAX - d->sum_W < d->W[y]) return 0;
        d->sum_W += d->W[y];
    }
    for (i = 0; i < d->nv; ++i) {
        uint32_t ball[DNA_MAX_BALL];
        int count = make_ball(d, d->v[i], ball), j;
        uint64_t load = 0;
        for (j = 0; j < count; ++j) load += d->W[ball[j]];
        if (load < scale) return 0;
    }
    d->u_dual = d->sum_W / scale;
    d->u_trivial = d->union_count / (uint64_t)d->min_ball;
    return d->u_dual == d->u_trivial;
}

static int write_u64_le(FILE *stream, uint64_t value) {
    unsigned char bytes[8];
    int i;
    for (i = 0; i < 8; ++i) bytes[i] = (unsigned char)(value >> (8 * i));
    return fwrite(bytes, 1, sizeof(bytes), stream) == sizeof(bytes);
}

static int write_certificate(Dual *d, const char *prefix, int iterations,
                             const char *method) {
    char path[4096];
    FILE *payload, *meta;
    uint64_t y, payload_count = 0;
    double runtime = wall_seconds() - d->start_time;
    if (snprintf(path, sizeof(path), "%s.payload.u64", prefix) >= (int)sizeof(path)) return 0;
    payload = fopen(path, "wb");
    if (payload == NULL) return 0;
    for (y = 0; y < d->ysize; ++y) {
        if (!d->W[y]) continue;
        if (!write_u64_le(payload, y) || !write_u64_le(payload, d->W[y])) {
            fclose(payload); return 0;
        }
        ++payload_count;
    }
    if (fflush(payload) != 0 || fsync(fileno(payload)) != 0 || fclose(payload) != 0) return 0;
    if (snprintf(path, sizeof(path), "%s.meta", prefix) >= (int)sizeof(path)) return 0;
    meta = fopen(path, "w");
    if (meta == NULL) return 0;
    fprintf(meta, "magic=DNADUAL1\n");
    fprintf(meta, "n=%d\nt=%d\ngc_mode=%s\ngc_min_pct=%d\ngc_max_pct=%d\n",
            d->cfg.n, d->cfg.t, d->cfg.gc_mode ? "bal45" : "strict",
            d->cfg.gc_min_pct, d->cfg.gc_max_pct);
    fprintf(meta, "max_run=%d\nstem=%d\nloop=%d\nno_pal4=%d\nno_pal6=%d\nboundary_run=%d\n",
            d->cfg.max_run, d->cfg.hairpin_stem, d->cfg.hairpin_loop,
            d->cfg.no_pal4, d->cfg.no_pal6, d->cfg.boundary_run);
    fprintf(meta, "scale=%llu\ny_union=%llu\nv_count=%zu\npayload_count=%llu\n",
            (unsigned long long)d->scale, (unsigned long long)d->union_count,
            d->nv, (unsigned long long)payload_count);
    fprintf(meta, "sum_W=%llu\nu_dual=%llu\nu_trivial=%llu\n",
            (unsigned long long)d->sum_W, (unsigned long long)d->u_dual,
            (unsigned long long)d->u_trivial);
    fprintf(meta, "iter_count=%d\nbest_iter=%d\ncertificate_method=%s\n",
            iterations, d->best_iter, method);
    fprintf(meta, "fractional_bound_estimate=%.12f\nmwu_eta=%.12f\nmwu_delta=%.12f\n",
            d->best_ratio, d->eta, d->delta);
    fprintf(meta, "runtime_sec=%.6f\npeak_rss_mb=%.3f\ntimed_out=%d\n",
            runtime, dna_peak_rss_mb(), d->timed_out);
    fprintf(meta, "heuristic_timed_out=%d\ncertification_timed_out=%d\n",
            d->heuristic_timed_out, d->certification_timed_out);
    fprintf(meta, "payload_sha256=PENDING\ncert_sha256=PENDING\n");
    if (fclose(meta) != 0) return 0;
    printf("DUAL_CERT prefix=%s method=%s scale=%llu V=%zu Y_union=%llu sum_W=%llu U_dual=%llu U_trivial=%llu iter=%d best_iter=%d timed_out=%d\n",
           prefix, method, (unsigned long long)d->scale, d->nv,
           (unsigned long long)d->union_count, (unsigned long long)d->sum_W,
           (unsigned long long)d->u_dual, (unsigned long long)d->u_trivial,
           iterations, d->best_iter, d->timed_out);
    return 1;
}

static int run(Dual *d, const char *prefix, int iterations) {
    uint64_t total = pow4u(d->cfg.n), z;
    size_t count = 0, k = 0;
    uint64_t uniform_bound;
    int iter = 0;
    int exact_ok;
    const char *method;
    d->start_time = wall_seconds();
    for (z = 0; z < total; ++z)
        if (dna_passes_config_enc((uint32_t)z, &d->cfg)) ++count;
    if (count == 0) {
        fprintf(stderr, "EMPTY_UNIVERSE n=%d t=%d gc_mode=%d\n", d->cfg.n, d->cfg.t, d->cfg.gc_mode);
        return 3;
    }
    d->nv = count;
    d->ysize = pow4u(d->cfg.n - d->cfg.t);
    d->v = (uint32_t *)xalloc(d->nv, sizeof(*d->v), 0);
    d->ball_size = (uint16_t *)xalloc(d->nv, sizeof(*d->ball_size), 0);
    d->loads = (double *)xalloc(d->nv, sizeof(*d->loads), 0);
    d->union_mark = (uint8_t *)xalloc(d->ysize, sizeof(*d->union_mark), 1);
    d->deg = (uint32_t *)xalloc(d->ysize, sizeof(*d->deg), 1);
    d->w = (double *)xalloc(d->ysize, sizeof(*d->w), 1);
    d->best_w = (double *)xalloc(d->ysize, sizeof(*d->best_w), 1);
    d->acc = (double *)xalloc(d->ysize, sizeof(*d->acc), 1);
    d->W = (uint64_t *)xalloc(d->ysize, sizeof(*d->W), 1);
    d->min_ball = INT_MAX;
    d->union_count = 0;
    d->max_deg = 1;
    for (z = 0; z < total; ++z) {
        uint32_t x = (uint32_t)z, ball[DNA_MAX_BALL];
        int bc, j;
        if (!dna_passes_config_enc(x, &d->cfg)) continue;
        bc = make_ball(d, x, ball);
        d->v[k] = x; d->ball_size[k] = (uint16_t)bc;
        if (bc < d->min_ball) d->min_ball = bc;
        for (j = 0; j < bc; ++j) {
            if (!d->union_mark[ball[j]]) {
                d->union_mark[ball[j]] = 1;
                ++d->union_count;
            }
            ++d->deg[ball[j]];
        }
        ++k;
    }
    if (k != d->nv) { fprintf(stderr, "ERROR: universe mismatch\n"); return 2; }
    for (z = 0; z < d->ysize; ++z) {
        if (d->union_mark[z]) {
            d->w[z] = 1.0;
            if ((int)d->deg[z] > d->max_deg) d->max_deg = (int)d->deg[z];
        }
    }
    d->u_trivial = d->union_count / (uint64_t)d->min_ball;
    if (!uniform_candidate(d)) {
        fprintf(stderr, "ERROR: exact uniform fallback certification failed\n");
        return 2;
    }
    uniform_bound = d->u_dual;
    memcpy(d->best_w, d->w, (size_t)d->ysize * sizeof(*d->w));
    d->best_ratio = (double)d->union_count / (double)d->min_ball;
    d->best_iter = 0;

    /* Normalize by the minimum load, then boost targets in nearly tight
     * constraints.  This is a multiplicative-weights covering heuristic;
     * the subsequent integer check is the only source of a reported bound.
     */
    for (iter = 0; iter < iterations && !expired(d); ++iter) {
        size_t i;
        double minimum, sum = 0.0, ratio;
        compute_loads(d, d->w);
        if (d->timed_out) break;
        minimum = INFINITY;
        for (i = 0; i < d->nv; ++i) if (d->loads[i] < minimum) minimum = d->loads[i];
        if (!(minimum > 0.0) || !isfinite(minimum)) break;
        for (z = 0; z < d->ysize; ++z) d->w[z] /= minimum;
        for (i = 0; i < d->nv; ++i) d->loads[i] /= minimum;
        for (z = 0; z < d->ysize; ++z) sum += d->w[z];
        ratio = sum; /* normalized minimum load is one */
        if (ratio < d->best_ratio) {
            d->best_ratio = ratio;
            memcpy(d->best_w, d->w, (size_t)d->ysize * sizeof(*d->w));
            d->best_iter = iter;
        }
        for (z = 0; z < d->ysize; ++z) d->acc[z] = 0.0;
        for (i = 0; i < d->nv; ++i) {
            if (d->loads[i] <= 1.0 + d->delta) {
                uint32_t ball[DNA_MAX_BALL];
                int count = make_ball(d, d->v[i], ball), j;
                double deficit = 1.0 + d->delta - d->loads[i];
                for (j = 0; j < count; ++j) d->acc[ball[j]] += deficit;
            }
            if ((i & 4095U) == 0 && expired(d)) break;
        }
        if (d->timed_out) break;
        for (z = 0; z < d->ysize; ++z) {
            if (d->union_mark[z]) {
                double exponent = d->eta * d->acc[z];
                if (exponent > 20.0) exponent = 20.0;
                d->w[z] *= exp(exponent);
                if (!isfinite(d->w[z])) d->w[z] = 1e100;
            }
        }
    }

    /* The heuristic clock and the exact-certification clock are separate.
     * A timeout while searching must not invalidate an otherwise exact
     * integer certificate; the independent verifier remains authoritative.
     */
    d->heuristic_timed_out = d->timed_out;
    d->time_limit += d->certification_grace;
    d->timed_out = 0;
    d->certification_timed_out = 0;
    exact_ok = exact_candidate(d, d->best_w, DEFAULT_SCALE);
    d->certification_timed_out = d->timed_out;
    if (exact_ok && d->u_dual <= uniform_bound) {
        method = "mwu_exact_integer";
    } else {
        if (!uniform_candidate(d)) {
            fprintf(stderr, "ERROR: exact uniform fallback certification failed\n");
            return 2;
        }
        method = "uniform_exact_integer_fallback";
    }
    if (!write_certificate(d, prefix, iter, method)) return 2;
    return 0;
}

static void usage(const char *program) {
    fprintf(stderr, "usage: %s -n N -t T [--gc-mode strict|bal] [--gc-min PCT] [--gc-max PCT] "
            "[--max-run K] [--hairpin-stem K] [--hairpin-loop K] [--no-pal4] [--no-pal6] "
            "[--boundary-run K] --out-prefix PATH [--time-limit SEC] [--iterations N] "
            "[--eta X] [--delta X] [--certification-grace SEC]\n", program);
}

int main(int argc, char **argv) {
    Dual d;
    const char *prefix = NULL;
    int i, iterations = 20;
    memset(&d, 0, sizeof(d));
    d.cfg.n = 8; d.cfg.t = 1; d.cfg.gc_mode = 0;
    d.cfg.gc_min_pct = 45; d.cfg.gc_max_pct = 55; d.cfg.max_run = 3;
    d.cfg.hairpin_stem = 3; d.cfg.hairpin_loop = 2;
    d.time_limit = 30.0; d.certification_grace = 180.0; d.eta = 0.1; d.delta = 0.05;
    for (i = 1; i < argc; ++i) {
        const char *arg = argv[i];
        if (strcmp(arg, "-n") == 0 && i + 1 < argc) d.cfg.n = atoi(argv[++i]);
        else if (strcmp(arg, "-t") == 0 && i + 1 < argc) d.cfg.t = atoi(argv[++i]);
        else if (strcmp(arg, "--gc-mode") == 0 && i + 1 < argc) {
            if (strcmp(argv[++i], "bal") == 0) d.cfg.gc_mode = 1;
            else if (strcmp(argv[i], "strict") == 0) d.cfg.gc_mode = 0;
            else { usage(argv[0]); return 2; }
        } else if (strcmp(arg, "--gc-min") == 0 && i + 1 < argc) d.cfg.gc_min_pct = atoi(argv[++i]);
        else if (strcmp(arg, "--gc-max") == 0 && i + 1 < argc) d.cfg.gc_max_pct = atoi(argv[++i]);
        else if (strcmp(arg, "--max-run") == 0 && i + 1 < argc) d.cfg.max_run = atoi(argv[++i]);
        else if (strcmp(arg, "--hairpin-stem") == 0 && i + 1 < argc) d.cfg.hairpin_stem = atoi(argv[++i]);
        else if (strcmp(arg, "--hairpin-loop") == 0 && i + 1 < argc) d.cfg.hairpin_loop = atoi(argv[++i]);
        else if (strcmp(arg, "--no-pal4") == 0) d.cfg.no_pal4 = 1;
        else if (strcmp(arg, "--no-pal6") == 0) d.cfg.no_pal6 = 1;
        else if (strcmp(arg, "--boundary-run") == 0 && i + 1 < argc) d.cfg.boundary_run = atoi(argv[++i]);
        else if (strcmp(arg, "--out-prefix") == 0 && i + 1 < argc) prefix = argv[++i];
        else if (strcmp(arg, "--time-limit") == 0 && i + 1 < argc) d.time_limit = atof(argv[++i]);
        else if (strcmp(arg, "--iterations") == 0 && i + 1 < argc) iterations = atoi(argv[++i]);
        else if (strcmp(arg, "--eta") == 0 && i + 1 < argc) d.eta = atof(argv[++i]);
        else if (strcmp(arg, "--delta") == 0 && i + 1 < argc) d.delta = atof(argv[++i]);
        else if (strcmp(arg, "--certification-grace") == 0 && i + 1 < argc) d.certification_grace = atof(argv[++i]);
        else { usage(argv[0]); return 2; }
    }
    if (!prefix || d.cfg.n < 2 || d.cfg.n > 12 || d.cfg.t < 1 || d.cfg.t > 3 || iterations < 0 ||
        d.eta < 0 || d.delta < 0 || d.certification_grace < 0) {
        usage(argv[0]); return 2;
    }
    return run(&d, prefix, iterations);
}
