.PHONY: all native-compiler native-asan test redteam internal-fault-checks showcase bench wheel docs clean
PYTHON ?= python3
ASAN_ENV = ASAN_OPTIONS=detect_leaks=1:halt_on_error=1:abort_on_error=1 UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1

all: native-compiler native-asan test
native-compiler:
	gcc -std=c11 -O2 -Wall -Wextra -Werror native/axiom_native.c -o axiom-native && strip axiom-native
native-asan:
	gcc -std=c11 -O2 -g -fno-omit-frame-pointer -fsanitize=address,undefined -Wall -Wextra -Werror native/axiom_native.c -o axiom-native-asan
test:
	$(ASAN_ENV) PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B -m unittest discover -s tests -p "test_*.py" -v
	$(ASAN_ENV) PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B -m unittest discover -s tests/adversarial -p "test_*.py" -v
redteam: native-asan
	$(ASAN_ENV) PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B -m unittest tests/adversarial/test_p0_regression_matrix.py tests/test_adversarial_redteam.py -v
internal-fault-checks:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B evals/run_evals.py
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B evals/run_live_llm_evals.py --backend simulated
showcase:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B examples/v2_ga/run_phase16_showcase.py
bench:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B benchmarks/run_benchmarks.py
wheel:
	$(PYTHON) setup.py bdist_wheel
docs:
	mkdocs build --strict
clean:
	rm -rf build/ dist/ *.egg-info/ site/ .axiom_cache/ axiom-native axiom-native-asan
