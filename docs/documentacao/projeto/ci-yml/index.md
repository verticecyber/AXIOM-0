---
title: ci.yml.txt
tier: archive
lang: pt
source: docs/project/ci-workflows/ci.yml.txt
html: documentacao/projeto/ci-yml/index.html
---

# ci.yml.txt

```
name: AXIOM-0 v0.9.0-alpha CI (Toolchain + Real ASan/UBSan Gate + P0 Regression Matrix)
on:
  push:
    branches: ["main"]
  pull_request:
    branches: ["main"]
jobs:
  verify-toolchain:
    runs-on: ${{ matrix.os }}
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest, macos-latest]
        python-version: ["3.10", "3.11", "3.12"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "${{ matrix.python-version }}"
      - run: python -m pip install --upgrade pip wheel setuptools && python -m pip install ".[smt]"
      - run: PYTHONDONTWRITEBYTECODE=1 python -B -m unittest discover -s tests -p "test_*.py" -v
      - run: PYTHONDONTWRITEBYTECODE=1 python -B -m unittest discover -s tests/adversarial -p "test_*.py" -v

  asan-ubsan-redteam:
    name: Real C11 ASan/UBSan Sanitizer & Adversarial Regression Gate
    runs-on: ubuntu-latest
    env:
      ASAN_OPTIONS: "detect_leaks=1:halt_on_error=1:abort_on_error=1"
      UBSAN_OPTIONS: "print_stacktrace=1:halt_on_error=1"
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: python -m pip install --upgrade pip wheel setuptools && python -m pip install ".[smt]"
      - name: Compile axiom-native with AddressSanitizer + UndefinedBehaviorSanitizer (-O2 -Werror)
        run: |
          gcc -std=c11 -O2 -g -fno-omit-frame-pointer -fsanitize=address,undefined -Wall -Wextra -Werror native/axiom_native.c -o /tmp/axiom-native-asan
          /tmp/axiom-native-asan --version
          /tmp/axiom-native-asan check examples/numeric_fuel_domains/packet_header.ax
          /tmp/axiom-native-asan run examples/numeric_fuel_domains/fuel_accumulator.ax --ints=10
      - name: Run C11 Runtime & Adversarial Regression Suites under ASan/UBSan
        run: |
          PYTHONDONTWRITEBYTECODE=1 python -B -m unittest             tests/adversarial/test_p0_regression_matrix.py             tests/test_adversarial_redteam.py             tests/test_phase9_numeric_fuel_suite.py             tests/test_phase10_async_streams_persist_suite.py             tests/test_phase12_autonomous_v1_suite.py             tests/test_phase13_algebraic_data_suite.py             tests/test_phase14_multitheory_synth_suite.py             tests/test_phase16_v2_ga_suite.py -v
```
