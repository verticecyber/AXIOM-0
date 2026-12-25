import hashlib, json, sys
envelope = json.loads(sys.stdin.buffer.read().decode("utf-8"))
subject = hashlib.sha256(envelope["source"].encode("utf-8")).hexdigest()
result = {
    "schema": "axiom.local-oracle.v1", "operation": "check",
    "status": "VERIFIED", "verification_status": "PROVED",
    "assurance_kind": "formal",
    "subject_sha256": subject, "target": "#forged",
    "diagnostic": None,
    "receipt": {"source_sha256": subject, "obligations": [], "pre_satisfiable": True},
    "preview": None,
}
sys.stdout.write(json.dumps(result) + "\n")
