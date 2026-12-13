"""Package resource resolver for AXIOM-0 v1.0.0."""
import os
_PKG_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
def get_runtime_header_path() -> str:
    local_rt = os.path.abspath("runtime/axiom_rt.h")
    return local_rt if os.path.exists(local_rt) else os.path.join(_PKG_DATA_DIR, "axiom_rt.h")
def get_native_compiler_source_path() -> str:
    local_nc = os.path.abspath("native/axiom_native.c")
    return local_nc if os.path.exists(local_nc) else os.path.join(_PKG_DATA_DIR, "axiom_native.c")
def get_primer_text() -> str:
    for c in (os.path.abspath("spec/AXIOM_PRIMER.txt"), os.path.join(_PKG_DATA_DIR, "AXIOM_PRIMER.txt")):
        if os.path.exists(c):
            with open(c, "r", encoding="utf-8") as _f: return _f.read()
    raise FileNotFoundError("AXIOM_PRIMER.txt not found")
def get_gbnf_grammar_text() -> str:
    for c in (os.path.abspath("spec/axiom0_v0.1.gbnf"), os.path.join(_PKG_DATA_DIR, "axiom0_v0.1.gbnf")):
        if os.path.exists(c):
            with open(c, "r", encoding="utf-8") as _f: return _f.read()
    raise FileNotFoundError("axiom0_v0.1.gbnf not found")
