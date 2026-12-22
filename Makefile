CC ?= gcc
PYTHON ?= python3
CFLAGS ?= -O3 -std=c11 -Wall -Wextra -Wpedantic -Werror -Wno-unused-result
NATIVE_FLAGS ?= -march=native -mtune=native
LDLIBS ?= -lm
CPPFLAGS ?= -Iinclude
MODE ?= pilot

.NOTPARALLEL:
.PHONY: all env compile test bounds search ablations checksums verify simulate simulate-full convergence figures figures-regenerated audit paper dual-verify dual-bounds clean distclean

all: env compile test bounds search ablations checksums verify simulate figures audit paper

env:
	@bash scripts/capture_env.sh

compile: bin/dna_indel_search bin/compute_bounds bin/test_engine_unit bin/compute_dual_mwu

bin/dna_indel_search: src/dna_indel_search.c include/dna_core.h
	@mkdir -p bin
	$(CC) $(CPPFLAGS) $(CFLAGS) $(NATIVE_FLAGS) -o $@ $< $(LDLIBS)

bin/compute_bounds: src/compute_bounds.c include/dna_core.h
	@mkdir -p bin
	$(CC) $(CPPFLAGS) $(CFLAGS) $(NATIVE_FLAGS) -o $@ $< $(LDLIBS)

bin/test_engine_unit: tests/test_engine_unit.c include/dna_core.h
	@mkdir -p bin
	$(CC) $(CPPFLAGS) $(CFLAGS) $(NATIVE_FLAGS) -o $@ $< $(LDLIBS)

bin/compute_dual_mwu: src/compute_dual_mwu.c include/dna_core.h
	@mkdir -p bin
	$(CC) $(CPPFLAGS) $(CFLAGS) $(NATIVE_FLAGS) -o $@ $< $(LDLIBS)

test: compile
	./bin/test_engine_unit
	$(PYTHON) tests/test_verifier.py
	$(PYTHON) tests/test_dual_verifier.py
	$(PYTHON) tests/test_dual_universe.py
	$(PYTHON) tests/test_high_trial_wrapper.py
	$(PYTHON) tests/test_release_archive.py

dual-verify:
	$(PYTHON) src/verify_dual_cert.py --all

dual-bounds:
	$(PYTHON) scripts/finalize_dual_bounds.py

bounds: compile
	./bin/compute_bounds
	$(PYTHON) scripts/generate_baselines.py

search: compile
	@MODE=$(MODE) bash scripts/run_matrix.sh

ablations: compile
	$(PYTHON) scripts/ablation_driver.py

checksums:
	@find data -type f -name '*.txt' -print0 | sort -z | xargs -0 sha256sum > data/checksums.sha256.tmp
	@mv data/checksums.sha256.tmp data/checksums.sha256

verify: checksums
	$(PYTHON) src/verify_codebook.py --manifest data/codebooks.csv --checksums data/checksums.sha256 --report results/verification_report.txt

simulate:
	$(PYTHON) src/simulate_dna_storage.py

simulate-full:
	$(PYTHON) src/simulate_full.py

convergence:
	bash scripts/run_convergence.sh

figures:
	$(PYTHON) src/generate_figures.py

figures-regenerated:
	FIGURE_DIR=results/figures_regenerated $(PYTHON) src/generate_figures.py

audit:
	$(PYTHON) src/audit_consistency.py

paper:
	@if command -v pdflatex >/dev/null 2>&1; then \
		cd paper && pdflatex -interaction=nonstopmode -halt-on-error main.tex && bibtex main && pdflatex -interaction=nonstopmode -halt-on-error main.tex && pdflatex -interaction=nonstopmode -halt-on-error main.tex; \
	else \
		$(PYTHON) src/lint_latex.py; \
	fi

clean:
	rm -rf bin
	find . -type f -name '*.tmp' -delete

distclean: clean
	rm -rf checkpoints results data
