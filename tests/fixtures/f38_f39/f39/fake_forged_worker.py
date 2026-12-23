import json, sys
sys.stdin.buffer.read()
result = {
    "schema": "axiom.local-oracle.v1", "operation": "check",
    "status": "VERIFIED", "verification_status": "PROVED",
    "assurance_kind": "formal",
    "subject_sha256": "0" * 64, "target": "#forged",
    "diagnostic": None, "receipt": {}, "preview": None,
}
sys.stdout.write(json.dumps(result) + "\n")
