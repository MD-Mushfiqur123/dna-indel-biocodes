#include "dna_core.h"

static void brute_ball(uint32_t x, int n, int t, uint32_t *out, int *count) {
    int i, j, c = 0;
    if (t == 1) {
        for (i = 0; i < n; ++i) out[c++] = dna_delete_one_enc(x, n, i);
    } else if (t == 2) {
        for (i = 0; i < n; ++i) {
            for (j = i + 1; j < n; ++j) {
                uint32_t y = dna_delete_one_enc(x, n, i);
                y = dna_delete_one_enc(y, n - 1, j - 1);
                out[c++] = y;
            }
        }
    } else {
        assert(0);
    }
    dna_sort_u32(out, (size_t)c);
    j = 0;
    for (i = 0; i < c; ++i) {
        if (j == 0 || out[i] != out[j - 1]) out[j++] = out[i];
    }
    *count = j;
}

static int banded_lcs(const char *a, const char *b, int n, int band) {
    int dp[DNA_MAX_N + 1][DNA_MAX_N + 1];
    int i, j;
    for (i = 0; i <= n; ++i) for (j = 0; j <= n; ++j) dp[i][j] = -100;
    dp[0][0] = 0;
    for (i = 0; i <= n; ++i) {
        for (j = 0; j <= n; ++j) {
            int best = -100;
            if (i == 0 && j == 0) continue;
            if (abs(i - j) > band) continue;
            if (i > 0 && j > 0 && a[i - 1] == b[j - 1] && dp[i - 1][j - 1] >= 0)
                best = dp[i - 1][j - 1] + 1;
            if (i > 0 && dp[i - 1][j] > best) best = dp[i - 1][j];
            if (j > 0 && dp[i][j - 1] > best) best = dp[i][j - 1];
            dp[i][j] = best;
        }
    }
    return dp[n][n];
}

static void test_encoding(void) {
    char out[DNA_MAX_N + 1];
    assert(dna_encode("AAAACCCC", 8) == UINT32_C(0x5500));
    assert(dna_encode("ACGTACGT", 8) == UINT32_C(0xE4E4));
    assert(dna_encode("TTTTGGGG", 8) == UINT32_C(0xAAFF));
    dna_decode(UINT32_C(0x5500), 8, out); assert(strcmp(out, "AAAACCCC") == 0);
    dna_decode(UINT32_C(0xE4E4), 8, out); assert(strcmp(out, "ACGTACGT") == 0);
    dna_decode(UINT32_C(0xAAFF), 8, out); assert(strcmp(out, "TTTTGGGG") == 0);
    assert(dna_gc_count_str("ACGTACGT", 8) == 4);
    assert(dna_gc_count_str("AAAACCCC", 8) == 4);
    assert(dna_max_run_str("AAACCCCT", 8) == 4);
    assert(dna_has_hairpin_str("ACGAACGT", 8, 3, 2) == 1);
    assert(dna_has_hairpin_str("AAAACCCC", 8, 3, 2) == 0);
    assert(dna_has_hairpin_str("ACGAACGT", 8, 4, 2) == 0); /* cannot fit */
    assert(dna_has_pal_kmer_str("AATT", 4, 4) == 1);
    assert(dna_has_pal_kmer_str("ACGT", 4, 4) == 1);
    assert(dna_has_pal_kmer_str("AAAA", 4, 4) == 0);
}

static void test_deletion_balls(void) {
    DnaRng rng;
    int trial;
    dna_rng_seed(&rng, UINT64_C(123456789));
    for (trial = 0; trial < 50000; ++trial) {
        int n = 2 + (int)dna_rng_bounded(&rng, 7);
        uint32_t x = 0, fast[DNA_MAX_BALL], brute[DNA_MAX_BALL];
        int i, fc, bc, t;
        for (i = 0; i < n; ++i) x |= (uint32_t)dna_rng_bounded(&rng, 4) << (2 * i);
        for (t = 1; t <= 2 && t < n; ++t) {
            fc = dna_deletion_ball_enc(x, n, t, fast);
            brute_ball(x, n, t, brute, &bc);
            dna_sort_u32(fast, (size_t)fc);
            assert(fc == bc);
            for (i = 0; i < fc; ++i) assert(fast[i] == brute[i]);
        }
    }
}

static void test_banded_lcs(void) {
    DnaRng rng;
    int trial;
    dna_rng_seed(&rng, UINT64_C(987654321));
    for (trial = 0; trial < 20000; ++trial) {
        int n = 2 + (int)dna_rng_bounded(&rng, 7);
        char a[DNA_MAX_N + 1], b[DNA_MAX_N + 1];
        int i, t;
        for (i = 0; i < n; ++i) {
            a[i] = dna_value_base(dna_rng_bounded(&rng, 4));
            b[i] = dna_value_base(dna_rng_bounded(&rng, 4));
        }
        a[n] = b[n] = '\0';
        for (t = 1; t <= 2 && t < n; ++t) {
            int full = dna_lcs_str(a, b, n, n);
            int banded = banded_lcs(a, b, n, t);
            assert((full >= n - t) == (banded >= n - t));
        }
    }
}

static void test_tenengolts(void) {
    /* Exhaustively check every Tenengolts class for n=4 over ACGT. */
    int n = 4, total = 256, a, b;
    for (a = 0; a < n; ++a) {
        for (b = 0; b < 4; ++b) {
            uint32_t members[256];
            int count = 0, i, j, k;
            for (i = 0; i < total; ++i) {
                uint32_t x = (uint32_t)i;
                int sum = 0, weighted = 0;
                for (j = 0; j < n; ++j) {
                    sum += (int)dna_symbol(x, j);
                    if (j > 0 && dna_symbol(x, j) >= dna_symbol(x, j - 1)) weighted += j;
                }
                if (weighted % n == a && sum % 4 == b) members[count++] = x;
            }
            for (i = 0; i < count; ++i) {
                uint32_t di[DNA_MAX_BALL];
                int ni = dna_deletion_ball_enc(members[i], n, 1, di);
                for (j = 0; j < ni; ++j) {
                    for (k = 0; k < i; ++k) {
                        uint32_t dk[DNA_MAX_BALL];
                        int nk = dna_deletion_ball_enc(members[k], n, 1, dk), q;
                        for (q = 0; q < nk; ++q) assert(di[j] != dk[q]);
                    }
                }
            }
        }
    }
}

int main(void) {
    test_encoding();
    test_deletion_balls();
    test_banded_lcs();
    test_tenengolts();
    printf("C unit tests: PASS (50,000 deletion-ball trials, 20,000 banded-LCS trials, Tenengolts n=4)\n");
    printf("peak_rss_mb=%.3f\n", dna_peak_rss_mb());
    return 0;
}
