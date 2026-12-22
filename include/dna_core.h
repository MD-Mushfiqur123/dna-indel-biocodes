#ifndef DNA_CORE_H
#define DNA_CORE_H

/* Pure ISO C11 primitives shared by the search and bounds programs.
 * Strand symbol zero is stored in the least significant two bits.
 */
#include <assert.h>
#include <inttypes.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>

#define DNA_MAX_N 15
#define DNA_MAX_BALL 512

typedef struct {
    int n;
    int t;
    int gc_mode;          /* 0: strict integer percent window; 1: bal45 */
    int gc_min_pct;
    int gc_max_pct;
    int max_run;
    int hairpin_stem;     /* 0 disables the hairpin filter */
    int hairpin_loop;
    int no_pal4;
    int no_pal6;
    int boundary_run;     /* prefix/suffix run cap; 0 disables */
} DnaConfig;

static inline int dna_base_value(char c) {
    switch (c) {
        case 'A': return 0;
        case 'C': return 1;
        case 'G': return 2;
        case 'T': return 3;
        default: return -1;
    }
}

static inline char dna_value_base(unsigned v) {
    static const char bases[4] = {'A', 'C', 'G', 'T'};
    return bases[v & 3U];
}

static inline char dna_complement_base(char c) {
    switch (c) {
        case 'A': return 'T';
        case 'C': return 'G';
        case 'G': return 'C';
        case 'T': return 'A';
        default: return c;
    }
}

static inline uint32_t dna_encode(const char *s, int n) {
    uint32_t x = 0;
    int i;
    assert(n >= 1 && n <= DNA_MAX_N);
    for (i = 0; i < n; ++i) {
        int v = dna_base_value(s[i]);
        assert(v >= 0);
        x |= (uint32_t)v << (2 * i);
    }
    return x;
}

static inline void dna_decode(uint32_t x, int n, char *out) {
    int i;
    assert(n >= 1 && n <= DNA_MAX_N);
    for (i = 0; i < n; ++i) {
        out[i] = dna_value_base((x >> (2 * i)) & 3U);
    }
    out[n] = '\0';
}

static inline unsigned dna_symbol(uint32_t x, int i) {
    return (x >> (2 * i)) & 3U;
}

static inline unsigned dna_gc_count_enc(uint32_t x, int n) {
    unsigned gc = 0;
    int i;
    for (i = 0; i < n; ++i) {
        unsigned b = dna_symbol(x, i);
        gc += (unsigned)(((b ^ (b >> 1)) & 1U) != 0U);
    }
    return gc;
}

static inline unsigned dna_gc_count_str(const char *s, int n) {
    unsigned gc = 0;
    int i;
    for (i = 0; i < n; ++i) {
        gc += (unsigned)(s[i] == 'C' || s[i] == 'G');
    }
    return gc;
}

static inline unsigned dna_max_run_enc(uint32_t x, int n) {
    unsigned best = 1, run = 1;
    int i;
    for (i = 1; i < n; ++i) {
        if (dna_symbol(x, i) == dna_symbol(x, i - 1)) {
            ++run;
        } else {
            run = 1;
        }
        if (run > best) best = run;
    }
    return best;
}

static inline unsigned dna_max_run_str(const char *s, int n) {
    unsigned best = 1, run = 1;
    int i;
    for (i = 1; i < n; ++i) {
        if (s[i] == s[i - 1]) ++run;
        else run = 1;
        if (run > best) best = run;
    }
    return best;
}

static inline int dna_has_hairpin_str(const char *s, int n, int stem, int loop) {
    int i, j, k;
    if (stem <= 0 || loop < 0 || 2 * stem + loop > n) return 0;
    for (i = 0; i + stem <= n; ++i) {
        for (j = i + stem + loop; j + stem <= n; ++j) {
            int match = 1;
            for (k = 0; k < stem; ++k) {
                if (s[i + k] != dna_complement_base(s[j + stem - 1 - k])) {
                    match = 0;
                    break;
                }
            }
            if (match) return 1;
        }
    }
    return 0;
}

static inline int dna_has_pal_kmer_str(const char *s, int n, int k) {
    int i, j;
    if (k <= 0 || k > n) return 0;
    for (i = 0; i + k <= n; ++i) {
        int match = 1;
        for (j = 0; j < k; ++j) {
            if (s[i + j] != dna_complement_base(s[i + k - 1 - j])) {
                match = 0;
                break;
            }
        }
        if (match) return 1;
    }
    return 0;
}

static inline int dna_boundary_ok_enc(uint32_t x, int n, int cap, int max_run) {
    int prefix = 1, suffix = 1, i;
    if (cap <= 0) return 1;
    if (2 * cap > max_run) return 0;
    for (i = 1; i < n && dna_symbol(x, i) == dna_symbol(x, 0); ++i) ++prefix;
    for (i = n - 2; i >= 0 && dna_symbol(x, i) == dna_symbol(x, n - 1); --i) ++suffix;
    if (prefix > cap || suffix > cap) return 0;
    return 1;
}

static inline int dna_passes_config_enc(uint32_t x, const DnaConfig *cfg) {
    int n = cfg->n;
    unsigned gc = dna_gc_count_enc(x, n);
    char s[DNA_MAX_N + 1];
    if (cfg->gc_mode == 1) {
        if ((int)gc < n / 2 || (int)gc > (n + 1) / 2) return 0;
    } else {
        if (100 * (int)gc < cfg->gc_min_pct * n) return 0;
        if (100 * (int)gc > cfg->gc_max_pct * n) return 0;
    }
    if (cfg->max_run > 0 && (int)dna_max_run_enc(x, n) > cfg->max_run) return 0;
    if (cfg->boundary_run > 0 &&
        !dna_boundary_ok_enc(x, n, cfg->boundary_run, cfg->max_run)) return 0;
    if (cfg->hairpin_stem > 0) {
        dna_decode(x, n, s);
        if (dna_has_hairpin_str(s, n, cfg->hairpin_stem, cfg->hairpin_loop)) return 0;
    }
    if (cfg->no_pal4 || cfg->no_pal6) {
        dna_decode(x, n, s);
        if (cfg->no_pal4 && dna_has_pal_kmer_str(s, n, 4)) return 0;
        if (cfg->no_pal6 && dna_has_pal_kmer_str(s, n, 6)) return 0;
    }
    return 1;
}

static inline uint32_t dna_delete_one_enc(uint32_t x, int n, int p) {
    uint32_t low_mask, high;
    assert(n >= 1 && n <= DNA_MAX_N && p >= 0 && p < n);
    low_mask = (1U << (2 * p)) - 1U;
    high = x >> (2 * (p + 1));
    return (high << (2 * p)) | (x & low_mask);
}

static inline void dna_sort_u32(uint32_t *a, size_t count) {
    size_t i, j;
    for (i = 1; i < count; ++i) {
        uint32_t v = a[i];
        j = i;
        while (j > 0 && a[j - 1] > v) {
            a[j] = a[j - 1];
            --j;
        }
        a[j] = v;
    }
}

/* Return the exact deduplicated t-deletion ball. t=0,1,2,3 are supported.
 * For t=1, deleting the first symbol of each maximal run emits every distinct
 * result once. For t=2, all pairs are generated, sorted, and deduplicated.
 */
static inline int dna_deletion_ball_enc(uint32_t x, int n, int t, uint32_t *out) {
    int i, j, count = 0;
    if (t == 0) {
        out[0] = x;
        return 1;
    }
    if (t == 1) {
        for (i = 0; i < n; ++i) {
            if (i == 0 || dna_symbol(x, i) != dna_symbol(x, i - 1)) {
                out[count++] = dna_delete_one_enc(x, n, i);
            }
        }
        return count;
    }
    if (t == 2 || t == 3) {
        if (t == 2) {
            for (i = 0; i < n; ++i) {
                for (j = i + 1; j < n; ++j) {
                    uint32_t y = dna_delete_one_enc(x, n, i);
                    y = dna_delete_one_enc(y, n - 1, j - 1);
                    out[count++] = y;
                }
            }
        } else {
            int k;
            if (n > 12) return -1;
            for (i = 0; i < n - 2; ++i) {
                for (j = i + 1; j < n - 1; ++j) {
                    for (k = j + 1; k < n; ++k) {
                        uint32_t y = dna_delete_one_enc(x, n, k);
                        y = dna_delete_one_enc(y, n - 1, j);
                        y = dna_delete_one_enc(y, n - 2, i);
                        out[count++] = y;
                    }
                }
            }
        }
        dna_sort_u32(out, (size_t)count);
        j = 0;
        for (i = 0; i < count; ++i) {
            if (j == 0 || out[i] != out[j - 1]) out[j++] = out[i];
        }
        return j;
    }
    return -1;
}

static inline void dna_tenengolts_params_enc(uint32_t x, int n, int *a, int *b) {
    int i, weighted = 0, sum = 0;
    for (i = 0; i < n; ++i) {
        int v = (int)dna_symbol(x, i);
        sum += v;
        if (i > 0 && (int)dna_symbol(x, i) >= (int)dna_symbol(x, i - 1)) weighted += i;
    }
    *a = weighted % n;
    *b = sum % 4;
}

static inline void dna_sort_u64(uint64_t *a, size_t count) {
    size_t i, j;
    for (i = 1; i < count; ++i) {
        uint64_t v = a[i];
        j = i;
        while (j > 0 && a[j - 1] > v) {
            a[j] = a[j - 1];
            --j;
        }
        a[j] = v;
    }
}

static inline int dna_lcs_str(const char *a, const char *b, int n, int m) {
    int dp[DNA_MAX_N + 1][DNA_MAX_N + 1];
    int i, j;
    assert(n <= DNA_MAX_N && m <= DNA_MAX_N);
    memset(dp, 0, sizeof(dp));
    for (i = 1; i <= n; ++i) {
        for (j = 1; j <= m; ++j) {
            if (a[i - 1] == b[j - 1]) dp[i][j] = dp[i - 1][j - 1] + 1;
            else {
                dp[i][j] = dp[i - 1][j];
                if (dp[i][j - 1] > dp[i][j]) dp[i][j] = dp[i][j - 1];
            }
        }
    }
    return dp[n][m];
}

static inline int dna_levenshtein_str(const char *a, const char *b, int n, int m) {
    int dp[DNA_MAX_N + 1][DNA_MAX_N + 1];
    int i, j;
    assert(n <= DNA_MAX_N && m <= DNA_MAX_N);
    for (i = 0; i <= n; ++i) dp[i][0] = i;
    for (j = 0; j <= m; ++j) dp[0][j] = j;
    for (i = 1; i <= n; ++i) {
        for (j = 1; j <= m; ++j) {
            int sub = dp[i - 1][j - 1] + (a[i - 1] != b[j - 1]);
            int del = dp[i - 1][j] + 1;
            int ins = dp[i][j - 1] + 1;
            dp[i][j] = sub;
            if (del < dp[i][j]) dp[i][j] = del;
            if (ins < dp[i][j]) dp[i][j] = ins;
        }
    }
    return dp[n][m];
}

static inline uint64_t dna_splitmix64(uint64_t *state) {
    uint64_t z;
    *state += UINT64_C(0x9e3779b97f4a7c15);
    z = *state;
    z = (z ^ (z >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94d049bb133111eb);
    return z ^ (z >> 31);
}

typedef struct { uint64_t s[4]; } DnaRng;

static inline void dna_rng_seed(DnaRng *rng, uint64_t seed) {
    uint64_t state = seed;
    int i;
    for (i = 0; i < 4; ++i) rng->s[i] = dna_splitmix64(&state);
}

static inline uint64_t dna_rng_next(DnaRng *rng) {
    uint64_t product = rng->s[1] * 5;
    uint64_t result = ((product << 7) | (product >> 57)) * 9;
    uint64_t t = rng->s[1] << 17;
    rng->s[2] ^= rng->s[0];
    rng->s[3] ^= rng->s[1];
    rng->s[1] ^= rng->s[2];
    rng->s[0] ^= rng->s[3];
    rng->s[2] ^= t;
    rng->s[3] = (rng->s[3] << 45) | (rng->s[3] >> 19);
    return result;
}

static inline uint32_t dna_rng_bounded(DnaRng *rng, uint32_t bound) {
    uint64_t threshold, value;
    if (bound == 0) return 0;
    /* Reject the short prefix so the accepted 64-bit range is divisible by
     * bound. This avoids the modulo bias of a simple value % bound. */
    threshold = (UINT64_C(0) - (uint64_t)bound) % (uint64_t)bound;
    do { value = dna_rng_next(rng); } while (value < threshold);
    return (uint32_t)(value % (uint64_t)bound);
}

typedef struct { uint32_t key; uint32_t enc; } DnaItem;

static inline uint32_t dna_lex_key(uint32_t x, int n) {
    uint32_t key = 0;
    int i;
    for (i = 0; i < n; ++i) {
        key |= dna_symbol(x, i) << (2 * (n - 1 - i));
    }
    return key;
}

static inline int dna_item_compare(const void *va, const void *vb) {
    const DnaItem *a = (const DnaItem *)va;
    const DnaItem *b = (const DnaItem *)vb;
    if (a->key < b->key) return -1;
    if (a->key > b->key) return 1;
    return 0;
}

static inline double dna_peak_rss_mb(void) {
    struct rusage usage;
    if (getrusage(RUSAGE_SELF, &usage) == 0) {
        return (double)usage.ru_maxrss / 1024.0;
    }
    return 0.0;
}

#endif
