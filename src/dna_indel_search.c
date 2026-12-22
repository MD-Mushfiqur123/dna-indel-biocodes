#define _POSIX_C_SOURCE 200809L
#include "dna_core.h"
#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <unistd.h>

#define MEMORY_CEILING (size_t)1234803097ULL
#define SAFETY_MARGIN (size_t)(64U * 1024U * 1024U)

static volatile sig_atomic_t stop_flag = 0;

static void handle_signal(int sig) {
    (void)sig;
    stop_flag = 1;
}

static double wall_seconds(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) == 0)
        return (double)ts.tv_sec + (double)ts.tv_nsec / 1000000000.0;
    return (double)time(NULL);
}

static uint64_t available_memory(void) {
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

static void die(const char *message) {
    fprintf(stderr, "ERROR: %s\n", message);
    exit(2);
}

typedef struct {
    size_t bytes;
    size_t memory_limit;
} AllocState;

static void *alloc_checked(AllocState *state, size_t count, size_t size,
                           const char *what, int clear) {
    size_t bytes;
    void *p;
    uint64_t available;
    if (count == 0) count = 1;
    if (size != 0 && count > SIZE_MAX / size) {
        fprintf(stderr, "ERROR: overflow allocating %s\n", what);
        exit(2);
    }
    bytes = count * size;
    if (bytes > state->memory_limit || state->bytes > state->memory_limit - bytes) {
        fprintf(stderr, "ERROR: allocation ceiling exceeded for %s (%zu bytes; limit=%zu)\n",
                what, bytes, state->memory_limit);
        exit(2);
    }
    available = available_memory();
    if (available != UINT64_MAX && (uint64_t)bytes + SAFETY_MARGIN > available) {
        fprintf(stderr, "ERROR: insufficient MemAvailable for %s (%zu bytes)\n", what, bytes);
        exit(2);
    }
    p = clear ? calloc(count, size) : malloc(bytes);
    if (p == NULL) {
        fprintf(stderr, "ERROR: malloc failed for %s (%zu bytes)\n", what, bytes);
        exit(2);
    }
    state->bytes += bytes;
    return p;
}

typedef struct {
    DnaConfig cfg;
    int edit_metric;
    uint32_t ysize;
    uint32_t edit_offset[3];
    uint32_t *v;
    size_t nv;
    uint16_t *ball_size;
    uint16_t *del_count;
    uint32_t *owner_xor;
    uint32_t *active;
    int32_t *pos;
    uint32_t *best;
    size_t best_count;
    uint32_t *order;
    AllocState allocation;
    double start_time;
    double time_to_best;
    double time_limit;
    int status_time_limited;
    const char *progress_path;
    double last_progress;
    size_t progress_iteration;
} Search;

static uint32_t pow4u(int exponent) {
    assert(exponent >= 0 && exponent <= 15);
    return 1U << (2 * exponent);
}

static uint64_t make_key(int length, uint32_t encoded) {
    return ((uint64_t)(uint32_t)length << 32) | (uint64_t)encoded;
}

static int edit_ball_keys(uint32_t x, int n, uint64_t *out) {
    uint64_t items[256];
    uint32_t deletions[DNA_MAX_BALL];
    int count = 0, i, b, p, nd, unique = 0;
    assert(n >= 2 && n <= 12);
    items[count++] = make_key(n, x);
    nd = dna_deletion_ball_enc(x, n, 1, deletions);
    for (i = 0; i < nd; ++i) items[count++] = make_key(n - 1, deletions[i]);
    for (i = 0; i < n; ++i) {
        unsigned old = dna_symbol(x, i);
        uint32_t mask = ~(3U << (2 * i));
        for (b = 0; b < 4; ++b) {
            if ((unsigned)b != old) {
                uint32_t y = (x & mask) | ((uint32_t)b << (2 * i));
                items[count++] = make_key(n, y);
            }
        }
    }
    for (p = 0; p <= n; ++p) {
        uint32_t low_mask = (1U << (2 * p)) - 1U;
        uint32_t high = x >> (2 * p);
        for (b = 0; b < 4; ++b) {
            uint32_t y = (high << (2 * p + 2)) |
                         ((uint32_t)b << (2 * p)) | (x & low_mask);
            items[count++] = make_key(n + 1, y);
        }
    }
    assert(count <= 256);
    dna_sort_u64(items, (size_t)count);
    for (i = 0; i < count; ++i) {
        if (unique == 0 || items[i] != items[unique - 1]) items[unique++] = items[i];
    }
    memcpy(out, items, (size_t)unique * sizeof(*out));
    return unique;
}

static int raw_ball_keys(const Search *s, uint32_t x, uint64_t *out) {
    uint32_t deleted[DNA_MAX_BALL];
    int count, i;
    if (s->edit_metric) {
        if (s->cfg.t != 1) return -1;
        return edit_ball_keys(x, s->cfg.n, out);
    }
    count = dna_deletion_ball_enc(x, s->cfg.n, s->cfg.t, deleted);
    if (count < 0) return -1;
    for (i = 0; i < count; ++i) out[i] = make_key(s->cfg.n - s->cfg.t, deleted[i]);
    return count;
}

static uint32_t ground_index(const Search *s, uint64_t key) {
    uint32_t encoded = (uint32_t)(key & UINT64_C(0xffffffff));
    if (!s->edit_metric) return encoded;
    {
        int length = (int)(key >> 32);
        if (length == s->cfg.n - 1) return encoded;
        if (length == s->cfg.n) return s->edit_offset[1] + encoded;
        return s->edit_offset[2] + encoded;
    }
}

/* Single-threaded active-list state for one search invocation. */
static size_t active_count;

static void maybe_progress(Search *s, const char *event) {
    double now;
    FILE *f;
    if (s->progress_path == NULL) return;
    now = wall_seconds();
    if (now - s->last_progress < 1.0 && strcmp(event, "best") != 0 &&
        strcmp(event, "final") != 0) return;
    f = fopen(s->progress_path, "a");
    if (f == NULL) return;
    fprintf(f, "%.6f,%zu,%zu,%zu,%.3f,%s\n",
            now - s->start_time, s->progress_iteration, active_count,
            s->best_count, dna_peak_rss_mb(), event);
    fclose(f);
    s->last_progress = now;
}

static void clear_state(Search *s) {
    size_t i;
    for (i = 0; i < active_count; ++i) s->pos[s->active[i]] = -1;
    active_count = 0;
    memset(s->del_count, 0, (size_t)s->ysize * sizeof(*s->del_count));
    memset(s->owner_xor, 0, (size_t)s->ysize * sizeof(*s->owner_xor));
}

static int can_add(const Search *s, uint32_t index) {
    uint64_t keys[DNA_MAX_BALL * 2];
    int count = raw_ball_keys(s, s->v[index], keys), i;
    if (count < 0) return 0;
    for (i = 0; i < count; ++i) {
        if (s->del_count[ground_index(s, keys[i])] != 0) return 0;
    }
    return 1;
}

static void add_index(Search *s, uint32_t index) {
    uint64_t keys[DNA_MAX_BALL * 2];
    int count = raw_ball_keys(s, s->v[index], keys), i;
    assert(count >= 0);
    assert(can_add(s, index));
    for (i = 0; i < count; ++i) {
        uint32_t y = ground_index(s, keys[i]);
        assert(s->del_count[y] < UINT16_MAX);
        ++s->del_count[y];
        s->owner_xor[y] ^= index + 1U;
    }
    s->pos[index] = (int32_t)active_count;
    s->active[active_count++] = index;
}

static void remove_index(Search *s, uint32_t index) {
    uint64_t keys[DNA_MAX_BALL * 2];
    int count = raw_ball_keys(s, s->v[index], keys), i;
    int32_t p = s->pos[index];
    uint32_t last;
    assert(p >= 0 && (size_t)p < active_count);
    for (i = 0; i < count; ++i) {
        uint32_t y = ground_index(s, keys[i]);
        assert(s->del_count[y] > 0);
        --s->del_count[y];
        s->owner_xor[y] ^= index + 1U;
    }
    last = s->active[active_count - 1];
    s->active[p] = last;
    s->pos[last] = p;
    s->pos[index] = -1;
    --active_count;
}

static void save_best_if_better(Search *s) {
    if (active_count > s->best_count) {
        memcpy(s->best, s->active, active_count * sizeof(*s->best));
        s->best_count = active_count;
        s->time_to_best = wall_seconds() - s->start_time;
        maybe_progress(s, "best");
    }
}

static void shuffle_order(Search *s, DnaRng *rng, size_t begin, size_t end) {
    size_t i;
    for (i = end; i > begin + 1; --i) {
        size_t j = begin + dna_rng_bounded(rng, (uint32_t)(i - begin));
        uint32_t tmp = s->order[i - 1];
        s->order[i - 1] = s->order[j];
        s->order[j] = tmp;
    }
}

static void make_order(Search *s, DnaRng *rng, int mode) {
    size_t i;
    if (mode == 0) {
        for (i = 0; i < s->nv; ++i) s->order[i] = (uint32_t)i;
        return;
    }
    if (mode == 1) {
        for (i = 0; i < s->nv; ++i) s->order[i] = (uint32_t)i;
        shuffle_order(s, rng, 0, s->nv);
        return;
    }
    {
        size_t histogram[DNA_MAX_BALL + 1] = {0};
        size_t start[DNA_MAX_BALL + 1] = {0};
        size_t cursor[DNA_MAX_BALL + 1] = {0};
        size_t offset = 0;
        int b;
        for (i = 0; i < s->nv; ++i) {
            assert(s->ball_size[i] <= DNA_MAX_BALL);
            ++histogram[s->ball_size[i]];
        }
        for (b = 0; b <= DNA_MAX_BALL; ++b) {
            start[b] = offset;
            cursor[b] = offset;
            offset += histogram[b];
        }
        for (i = 0; i < s->nv; ++i) {
            int b = s->ball_size[i];
            s->order[cursor[b]++] = (uint32_t)i;
        }
        for (b = 0; b <= DNA_MAX_BALL; ++b)
            if (histogram[b] > 1) shuffle_order(s, rng, start[b], start[b] + histogram[b]);
    }
}

static int time_expired(Search *s) {
    if (stop_flag) return 1;
    if (s->time_limit > 0.0 && wall_seconds() - s->start_time >= s->time_limit) {
        s->status_time_limited = 1;
        return 1;
    }
    return 0;
}

static void greedy_pass(Search *s) {
    size_t k;
    for (k = 0; k < s->nv; ++k) {
        uint32_t index;
        if ((k & 4095U) == 0 && time_expired(s)) return;
        if ((k & 65535U) == 0) maybe_progress(s, "greedy");
        index = s->order[k];
        if (s->pos[index] < 0 && can_add(s, index)) add_index(s, index);
    }
    save_best_if_better(s);
    maybe_progress(s, "greedy_end");
}

static void restore_best(Search *s) {
    size_t i;
    clear_state(s);
    for (i = 0; i < s->best_count; ++i) add_index(s, s->best[i]);
}

static void tenengolts_seed(Search *s, DnaRng *rng) {
    size_t classes = (size_t)s->cfg.n * 4;
    uint32_t *counts = (uint32_t *)calloc(classes, sizeof(*counts));
    size_t i;
    int best_class = 0;
    if (counts == NULL) die("Tenengolts class allocation failed");
    for (i = 0; i < s->nv; ++i) {
        int a, b;
        dna_tenengolts_params_enc(s->v[i], s->cfg.n, &a, &b);
        ++counts[(size_t)a * 4 + (size_t)b];
    }
    for (i = 1; i < classes; ++i) if (counts[i] > counts[best_class]) best_class = (int)i;
    clear_state(s);
    for (i = 0; i < s->nv; ++i) {
        int a, b;
        dna_tenengolts_params_enc(s->v[i], s->cfg.n, &a, &b);
        if ((size_t)a * 4 + (size_t)b == (size_t)best_class && can_add(s, (uint32_t)i))
            add_index(s, (uint32_t)i);
    }
    free(counts);
    make_order(s, rng, 2);
}

static void iterated_local_search(Search *s, DnaRng *rng) {
    size_t iteration = 0;
    while (!time_expired(s)) {
        size_t remove_count, j;
        if (s->best_count < 2) break;
        s->progress_iteration = iteration;
        restore_best(s);
        remove_count = 1 + (size_t)dna_rng_bounded(rng, 8);
        if (remove_count > active_count / 10 + 1) remove_count = active_count / 10 + 1;
        if (remove_count > active_count) remove_count = active_count;
        for (j = 0; j < remove_count && active_count > 0; ++j) {
            size_t p = dna_rng_bounded(rng, (uint32_t)active_count);
            remove_index(s, s->active[p]);
        }
        make_order(s, rng, (iteration & 1U) ? 1 : 2);
        greedy_pass(s);
        save_best_if_better(s);
        if (active_count < s->best_count) restore_best(s);
        maybe_progress(s, "ils");
        ++iteration;
    }
}

static int self_check(Search *s) {
    uint16_t *check = (uint16_t *)alloc_checked(&s->allocation, s->ysize,
                                                sizeof(*check), "self-check", 1);
    size_t i;
    int ok = 1;
    for (i = 0; i < s->best_count; ++i) {
        uint64_t keys[DNA_MAX_BALL * 2];
        int count = raw_ball_keys(s, s->v[s->best[i]], keys), j;
        for (j = 0; j < count; ++j) {
            uint32_t y = ground_index(s, keys[j]);
            if (check[y] != 0) { ok = 0; goto done; }
            check[y] = 1;
        }
    }
    if (ok && s->best_count <= 400) {
        for (i = 0; i < s->best_count && ok; ++i) {
            size_t j;
            char a[DNA_MAX_N + 1], b[DNA_MAX_N + 1];
            dna_decode(s->v[s->best[i]], s->cfg.n, a);
            for (j = i + 1; j < s->best_count; ++j) {
                dna_decode(s->v[s->best[j]], s->cfg.n, b);
                if (s->edit_metric) {
                    if (dna_levenshtein_str(a, b, s->cfg.n, s->cfg.n) < 3) { ok = 0; break; }
                } else {
                    if (dna_lcs_str(a, b, s->cfg.n, s->cfg.n) > s->cfg.n - s->cfg.t - 1) {
                        ok = 0; break;
                    }
                }
            }
        }
    }
done:
    free(check);
    return ok;
}

static int write_codebook(const Search *s, const char *path) {
    DnaItem *items;
    char tmp_path[4096];
    FILE *f;
    size_t i;
    int ok = 1;
    if (s->best_count == 0 || s->best_count > SIZE_MAX / sizeof(*items)) return 0;
    items = (DnaItem *)malloc(s->best_count * sizeof(*items));
    if (items == NULL) return 0;
    for (i = 0; i < s->best_count; ++i) {
        items[i].enc = s->v[s->best[i]];
        items[i].key = dna_lex_key(items[i].enc, s->cfg.n);
    }
    qsort(items, s->best_count, sizeof(*items), dna_item_compare);
    if (snprintf(tmp_path, sizeof(tmp_path), "%s.tmp", path) >= (int)sizeof(tmp_path)) {
        free(items); return 0;
    }
    f = fopen(tmp_path, "wb");
    if (f == NULL) { free(items); return 0; }
    for (i = 0; i < s->best_count; ++i) {
        char strand[DNA_MAX_N + 1];
        dna_decode(items[i].enc, s->cfg.n, strand);
        if (fprintf(f, "%s\n", strand) < 0) { ok = 0; break; }
    }
    if (fflush(f) != 0 || fsync(fileno(f)) != 0) ok = 0;
    if (fclose(f) != 0) ok = 0;
    if (ok && rename(tmp_path, path) != 0) ok = 0;
    if (!ok) remove(tmp_path);
    free(items);
    return ok;
}

static void usage(const char *program) {
    fprintf(stderr,
        "usage: %s -n N -t T [--metric indel|edit] [--gc-min PCT --gc-max PCT] "
        "[--gc-mode strict|bal] [--max-run K] [--hairpin-stem K --hairpin-loop K] "
        "[--no-pal4] [--no-pal6] [--boundary-run K] [--algo greedy|random|runaware|tenengolts|ils|hybrid] "
        "[--seed N] [--time-limit SEC] [--out PATH] [--progress PATH] [--self-check] "
        "[--memory-limit-mib MB]\n", program);
}

int main(int argc, char **argv) {
    Search s;
    DnaRng rng;
    const char *out_path = "data/codebook.txt";
    int i, algo = 2, order_mode = 2, self_check_requested = 1;
    uint64_t seed = 101, total;
    size_t count = 0, k = 0;
    double begin;
    memset(&s, 0, sizeof(s));
    s.allocation.memory_limit = MEMORY_CEILING;
    s.cfg.n = 8; s.cfg.t = 1; s.cfg.gc_mode = 0;
    s.cfg.gc_min_pct = 45; s.cfg.gc_max_pct = 55; s.cfg.max_run = 3;
    s.cfg.hairpin_stem = 3; s.cfg.hairpin_loop = 2;
    s.time_limit = 30.0;
    for (i = 1; i < argc; ++i) {
        const char *arg = argv[i];
        if (strcmp(arg, "-n") == 0 && i + 1 < argc) s.cfg.n = atoi(argv[++i]);
        else if (strcmp(arg, "-t") == 0 && i + 1 < argc) s.cfg.t = atoi(argv[++i]);
        else if (strcmp(arg, "--metric") == 0 && i + 1 < argc) {
            if (strcmp(argv[++i], "edit") == 0) s.edit_metric = 1;
            else if (strcmp(argv[i], "indel") == 0) s.edit_metric = 0;
            else die("metric must be indel or edit");
        } else if (strcmp(arg, "--gc-min") == 0 && i + 1 < argc) s.cfg.gc_min_pct = atoi(argv[++i]);
        else if (strcmp(arg, "--gc-max") == 0 && i + 1 < argc) s.cfg.gc_max_pct = atoi(argv[++i]);
        else if (strcmp(arg, "--gc-mode") == 0 && i + 1 < argc) {
            if (strcmp(argv[++i], "bal") == 0) s.cfg.gc_mode = 1;
            else if (strcmp(argv[i], "strict") == 0) s.cfg.gc_mode = 0;
            else die("gc-mode must be strict or bal");
        } else if (strcmp(arg, "--max-run") == 0 && i + 1 < argc) s.cfg.max_run = atoi(argv[++i]);
        else if (strcmp(arg, "--hairpin-stem") == 0 && i + 1 < argc) s.cfg.hairpin_stem = atoi(argv[++i]);
        else if (strcmp(arg, "--hairpin-loop") == 0 && i + 1 < argc) s.cfg.hairpin_loop = atoi(argv[++i]);
        else if (strcmp(arg, "--no-pal4") == 0) s.cfg.no_pal4 = 1;
        else if (strcmp(arg, "--no-pal6") == 0) s.cfg.no_pal6 = 1;
        else if (strcmp(arg, "--boundary-run") == 0 && i + 1 < argc) s.cfg.boundary_run = atoi(argv[++i]);
        else if (strcmp(arg, "--algo") == 0 && i + 1 < argc) {
            const char *a = argv[++i];
            if (strcmp(a, "greedy") == 0) algo = 0;
            else if (strcmp(a, "runaware") == 0) algo = 1;
            else if (strcmp(a, "tenengolts") == 0) algo = 3;
            else if (strcmp(a, "ils") == 0) algo = 4;
            else if (strcmp(a, "hybrid") == 0) algo = 5;
            else if (strcmp(a, "random") == 0) algo = 6;
            else die("unsupported algo; use greedy, random, runaware, tenengolts, ils, or hybrid");
        } else if (strcmp(arg, "--seed") == 0 && i + 1 < argc) seed = strtoull(argv[++i], NULL, 10);
        else if (strcmp(arg, "--time-limit") == 0 && i + 1 < argc) s.time_limit = atof(argv[++i]);
        else if (strcmp(arg, "--out") == 0 && i + 1 < argc) out_path = argv[++i];
        else if (strcmp(arg, "--progress") == 0 && i + 1 < argc) s.progress_path = argv[++i];
        else if (strcmp(arg, "--memory-limit-mib") == 0 && i + 1 < argc) {
            double mib = atof(argv[++i]);
            if (!(mib > 0.0) || mib > 1177.6) die("memory limit must be in (0,1177.6] MiB");
            s.allocation.memory_limit = (size_t)(mib * 1024.0 * 1024.0);
        }
        else if (strcmp(arg, "--self-check") == 0) self_check_requested = 1;
        else if (strcmp(arg, "--no-self-check") == 0) self_check_requested = 0;
        else if (strcmp(arg, "--help") == 0) { usage(argv[0]); return 0; }
        else { usage(argv[0]); return 2; }
    }
    if (s.cfg.n < 2 || s.cfg.n > 12 || s.cfg.t < 1 || s.cfg.t > 3 ||
        (s.edit_metric && s.cfg.t != 1)) {
        die("supported search cases: n=2..12, indel t=1..3, or edit t=1");
    }
    if (s.cfg.max_run < 1 || s.cfg.max_run > s.cfg.n || s.cfg.gc_min_pct < 0 ||
        s.cfg.gc_max_pct > 100 || s.cfg.gc_min_pct > s.cfg.gc_max_pct)
        die("invalid GC/run parameters");
    if (s.cfg.hairpin_stem < 0 || s.cfg.hairpin_loop < 0) die("invalid hairpin parameters");
    signal(SIGINT, handle_signal);
    signal(SIGTERM, handle_signal);
    dna_rng_seed(&rng, seed);
    s.start_time = wall_seconds();
    begin = s.start_time;
    s.time_to_best = 0.0;
    total = UINT64_C(1) << (2 * s.cfg.n);
    for (k = 0; k < total; ++k) {
        if (dna_passes_config_enc((uint32_t)k, &s.cfg)) ++count;
    }
    if (count == 0) {
        fprintf(stderr, "ERROR: feasible universe is empty (check strict GC rounding, especially n=9)\n");
        return 2;
    }
    s.nv = count;
    s.v = (uint32_t *)alloc_checked(&s.allocation, s.nv, sizeof(*s.v), "universe", 0);
    s.ball_size = (uint16_t *)alloc_checked(&s.allocation, s.nv, sizeof(*s.ball_size), "ball sizes", 0);
    s.pos = (int32_t *)alloc_checked(&s.allocation, s.nv, sizeof(*s.pos), "active positions", 0);
    s.active = (uint32_t *)alloc_checked(&s.allocation, s.nv, sizeof(*s.active), "active list", 0);
    s.best = (uint32_t *)alloc_checked(&s.allocation, s.nv, sizeof(*s.best), "best list", 0);
    s.order = (uint32_t *)alloc_checked(&s.allocation, s.nv, sizeof(*s.order), "candidate order", 0);
    for (k = 0; k < s.nv; ++k) s.pos[k] = -1;
    k = 0;
    for (total = UINT64_C(1) << (2 * s.cfg.n), count = 0; count < total; ++count) {
        uint32_t x = (uint32_t)count;
        uint64_t keys[DNA_MAX_BALL * 2];
        int ball_count;
        if (!dna_passes_config_enc(x, &s.cfg)) continue;
        ball_count = raw_ball_keys(&s, x, keys);
        if (ball_count < 0 || ball_count > DNA_MAX_BALL * 2) die("invalid deletion/edit ball size");
        s.v[k] = x;
        s.ball_size[k] = (uint16_t)ball_count;
        ++k;
    }
    if (k != s.nv) die("universe enumeration changed between passes");
    if (s.edit_metric) {
        s.edit_offset[0] = 0;
        s.edit_offset[1] = pow4u(s.cfg.n - 1);
        s.edit_offset[2] = s.edit_offset[1] + pow4u(s.cfg.n);
        s.ysize = s.edit_offset[2] + pow4u(s.cfg.n + 1);
    } else {
        s.ysize = pow4u(s.cfg.n - s.cfg.t);
    }
    s.del_count = (uint16_t *)alloc_checked(&s.allocation, s.ysize, sizeof(*s.del_count), "deletion counts", 1);
    s.owner_xor = (uint32_t *)alloc_checked(&s.allocation, s.ysize, sizeof(*s.owner_xor), "owner XOR", 1);
    active_count = 0;
    if (s.progress_path != NULL) {
        FILE *progress = fopen(s.progress_path, "w");
        if (progress == NULL) die("could not open progress output");
        fprintf(progress, "elapsed_sec,iteration,current_size,best_size,peak_rss_mb,event\n");
        fclose(progress);
    }
    if (algo == 3) tenengolts_seed(&s, &rng);
    order_mode = (algo == 0 || algo == 5) ? 0 : ((algo == 1 || algo == 3) ? 2 : 1);
    if (algo != 3) make_order(&s, &rng, order_mode);
    if (algo == 3) {
        /* tenengolts_seed already installed its run-aware order. */
    }
    greedy_pass(&s);
    save_best_if_better(&s);
    if ((algo == 4 || algo == 5) && !time_expired(&s)) iterated_local_search(&s, &rng);
    if (self_check_requested && !self_check(&s)) die("internal self-check failed; output not promoted");
    if (!write_codebook(&s, out_path)) die("could not atomically write codebook");
    maybe_progress(&s, "final");
    {
        double rate2 = s.best_count > 0 ? log2((double)s.best_count) / s.cfg.n : 0.0;
        printf("RESULT n=%d t=%d metric=%s V=%zu C=%zu rate2=%.12f rate4=%.12f "
               "runtime_sec=%.6f time_to_best_sec=%.6f peak_rss_mb=%.3f verified=%s status=%s seed=%llu algo=%d "
               "memory_limit_mib=%.1f allocation_bytes=%zu csr=DISABLED\n",
               s.cfg.n, s.cfg.t, s.edit_metric ? "edit" : "indel", s.nv, s.best_count,
               rate2, rate2 / 2.0, wall_seconds() - begin, s.time_to_best,
               dna_peak_rss_mb(), self_check_requested ? "SELF_CHECK_PASS" : "NOT_RUN",
               s.status_time_limited ? "time_limited" : "complete", (unsigned long long)seed, algo,
               (double)s.allocation.memory_limit / (1024.0 * 1024.0), s.allocation.bytes);
    }
    return 0;
}
