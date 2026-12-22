---
title: live_c11_asan_ubsan_RT03_RT04_RT05_RT06.log
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-SEC-002A/live_c11_asan_ubsan_RT03_RT04_RT05_RT06.log
html: documentacao/arquivo/03-prototipos-e-benchmarks-ax-sec-002a/live-c11-asan-ubsan-rt03-rt04-rt05-rt06/index.html
---

# live_c11_asan_ubsan_RT03_RT04_RT05_RT06.log

```
[AUDIT_START] repo=/home/bard/axiom0_monorepo | tree_sha256_before=50e3617fb429e025124c3f769a820171050e325e1918ebf07e077dc7f145b57e

=== [RT-06] Python Source Tree Compilation Check ===
py_compile: ok=5, broken=10
  BROKEN: axiomc/codegen_gpu.py -> Sorry: IndentationError: expected an indented block after 'if' statement on line 39 (codegen_gpu.py, line 40)
  BROKEN: axiomc/codegen_x86_64.py -> Sorry: IndentationError: expected an indented block after function definition on line 55 (codegen_x86_64.py, line 56)
  BROKEN: axiomc/net_swarm.py -> Sorry: IndentationError: expected an indented block after 'if' statement on line 63 (net_swarm.py, line 64)
  BROKEN: axiomc/registry.py -> Sorry: IndentationError: expected an indented block after function definition on line 79 (registry.py, line 80)
  BROKEN: axiomc/replay.py -> Sorry: IndentationError: expected an indented block after function definition on line 66 (replay.py, line 67)
  BROKEN: axiomc/resources.py -> Sorry: IndentationError: expected an indented block after 'for' statement on line 11 (resources.py, line 12)
  BROKEN: axiomc/ucan.py -> Sorry: IndentationError: expected an indented block after 'for' statement on line 25 (ucan.py, line 26)
  BROKEN: examples/autonomous_v1/run_phase12_showcase.py -> Sorry: IndentationError: expected an indented block after 'try' statement on line 20 (run_phase12_showcase.py, line 22)
  BROKEN: examples/distributed_swarm_replay/run_phase11_showcase.py -> Sorry: IndentationError: expected an indented block after 'try' statement on line 23 (run_phase11_showcase.py, line 24)
  BROKEN: tests/test_phase16_v2_ga_suite.py -> File "/home/bard/axiom0_monorepo/tests/test_phase16_v2_ga_suite.py", line 2
    import json,
                ^
SyntaxError: invalid syntax

=== [RT-04] GCC Strict `-O1 -fsanitize=address,undefined -Wall -Wextra -Werror` ===
strict_cc_rc=1
/home/bard/axiom0_monorepo/native/axiom_native.c: In function ‘ax_compute_node_hash’:
/home/bard/axiom0_monorepo/native/axiom_native.c:512:59: error: ‘]’ directive output may be truncated writing 1 byte into a region of size between 0 and 254 [-Werror=format-truncation=]
  512 |                     snprintf(cargs, sizeof(cargs), "[%s,%s]", lhs, rhs);
      |                                                           ^
/home/bard/axiom0_monorepo/native/axiom_native.c:512:21: note: ‘snprintf’ output between 4 and 258 bytes into a destination of size 256
  512 |                     snprintf(cargs, sizeof(cargs), "[%s,%s]", lhs, rhs);
      |                     ^~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
/home/bard/axiom0_monorepo/native/axiom_native.c:525:83: error: ‘]’ directive output may be truncated writing 1 byte into a region of size between 0 and 254 [-Werror=format-truncation=]
  525 |                     if (strcmp(p0, p1) > 0) snprintf(cargs, sizeof(cargs), "[%s,%s]", p1, p0);
      |                                                                                   ^
/home/bard/axiom0_monorepo/native/axiom_native.c:525:45: note: ‘snprintf’ output between 4 and 258 bytes into a destination of size 256
  525 |                     if (strcmp(p0, p1) > 0) snprintf(cargs, sizeof(cargs), "[%s,%s]", p1, p0);
      |                                             ^~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
cc1: all warnings being treated as errors

=== [RT-03] UBSan Signed Integer Overflow in `ax_verify_program` ===
rt03_rc=1
/home/bard/axiom0_monorepo/native/axiom_native.c:1058:81: runtime error: signed integer overflow: 9223372036854775807 + 2 cannot be represented in type 'long int'
    #0 0x55cd285ad7d0 in ax_verify_program /home/bard/axiom0_monorepo/native/axiom_native.c:1058
    #1 0x55cd285bb5de in main /home/bard/axiom0_monorepo/native/axiom_native.c:2098
    #2 0x7efcb6f29249  (/lib/x86_64-linux-gnu/libc.so.6+0x27249)
    #3 0x7efcb6f29304 in __libc_start_main (/lib/x86_64-linux-gnu/libc.so.6+0x27304)
    #4 0x55cd2858a520 in _start (/tmp/ax_rt_native_asan+0x55520)

=== [RT-05] ASan Stack-Overflow in `ax_eval_node` ===
rt05_rc=-6
AddressSanitizer:DEADLYSIGNAL
=================================================================
==84==ERROR: AddressSanitizer: stack-overflow on address 0x7f8615cf4a5c (pc 0x55686728ed0d bp 0x7f8615cfebf0 sp 0x7f8615cf49d0 T0)
    #0 0x55686728ed0d in ax_eval_node /home/bard/axiom0_monorepo/native/axiom_native.c:854
    #1 0x556867292908 in ax_eval_node /home/bard/axiom0_monorepo/native/axiom_native.c:955
    #2 0x556867292908 in ax_eval_node /home/bard/axiom0_monorepo/native/axiom_native.c:955
    #3 0x556867292908 in ax_eval_node /home/bard/axiom0_monorepo/native/axiom_native.c:955
    #4 0x556867292908 in ax_eval_node /home/bard/axiom0_monorepo/native/axiom_native.c:955
    #5 0x556867292908 in ax_eval_node /home/bard/axiom0_monorepo/native/axiom_native.c:955
    #6 0x556867292908 in ax_eval_node /home/bard/axiom0_monorepo/native/axiom_native.c:955
    #7 0x556867292908 in ax_eval_nod

[NOTE] `axiomc/smt_verifier.py` absent in partial container reset; see `transcript_session1_RT01_RT06_raw.txt` for captured verbatim execution logs.

[AUDIT_END] tree_sha256_after=50e3617fb429e025124c3f769a820171050e325e1918ebf07e077dc7f145b57e | unmodified=True
```
