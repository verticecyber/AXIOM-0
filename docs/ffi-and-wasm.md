# Capability-FFI (`@extern @cap`) & WebAssembly 1.0 (`0.9.0-alpha`)

`@extern` binds C/WASI host functions with mandatory `<Origin:External>` return annotations. Note: interprocedural taint declassification rules and WebAssembly `Int64` overflow trap parity are under active hardening in Phases 20 and 23.
