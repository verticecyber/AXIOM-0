#!/usr/bin/env bash
# G42 gate: reproducible wheel/OCI builds, offline wheelhouse, cold
# installs on CPython 3.11/3.12 outside the checkout, OCI run without
# network, F41->F42 compat restore, SBOM/provenance verification and
# the dedicated suite. Logs and artifacts land in $F42_EVIDENCE
# (default ~/axiom-f42-tmp/evidence42), outside the source tree.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
AXIOM="${AXIOM:-$ROOT/.venv/bin/axiom}"
if [ ! -x "$AXIOM" ]; then AXIOM="axiom"; fi
PY="${PYTHON:-$ROOT/.venv/bin/python}"
if [ ! -x "$PY" ]; then PY="python3"; fi
EVIDENCE="${F42_EVIDENCE:-$HOME/axiom-f42-tmp/evidence42}"
export F42_EVIDENCE="$EVIDENCE"
mkdir -p "$EVIDENCE/logs" "$EVIDENCE/dist-a" "$EVIDENCE/dist-b"
export PYTHONDONTWRITEBYTECODE=1
# Candidate version derives from pyproject.toml (single source);
# historical predecessor wheels keep their own checkout version.
VERSION="$("$PY" -c 'import tomllib; print(tomllib.load(open("pyproject.toml","rb"))["project"]["version"])')"
WHEEL_NAME="axiom0-${VERSION}-py3-none-any.whl"
OCI_TAG="axiom0:${VERSION}"
export VERSION WHEEL_NAME OCI_TAG
fail() { echo "check_phase42: FAIL: $*" >&2; exit 1; }
HEAD="$(git rev-parse HEAD)"
[ -z "$(git status --porcelain)" ] || fail "release source must be committed and clean"
case "$(realpath "$EVIDENCE")/" in "$ROOT/"*) fail "evidence must be outside the checkout";; esac
unset PYTHONHOME PYTHONPATH
EPOCH="$(git show -s --format=%ct "$HEAD")"
echo "evidence: $EVIDENCE (HEAD=$HEAD, SOURCE_DATE_EPOCH=$EPOCH)"

# --- 1. two independent wheel builds from the same commit -------------------
for side in a b; do
  rm -rf "$EVIDENCE/src-$side" "$EVIDENCE/dist-$side"
  mkdir -p "$EVIDENCE/src-$side" "$EVIDENCE/dist-$side"
  git archive "$HEAD" | tar -x -C "$EVIDENCE/src-$side"
  (cd "$EVIDENCE/src-$side" \
    && TZ=UTC LC_ALL=C.UTF-8 PYTHONHASHSEED=0 SOURCE_DATE_EPOCH="$EPOCH" \
         PIP_NO_INDEX=1 "$PY" -m pip wheel --no-build-isolation \
         --no-deps -w "$EVIDENCE/dist-$side" . > "$EVIDENCE/logs/wheel-$side.log" 2>&1) \
    || fail "wheel build $side failed (see logs/wheel-$side.log)"
done
WHEEL_A="$(ls "$EVIDENCE"/dist-a/axiom0-*.whl)"
WHEEL_B="$(ls "$EVIDENCE"/dist-b/axiom0-*.whl)"
[ "$(basename "$WHEEL_A")" = "$WHEEL_NAME" ] \
  || fail "unexpected wheel name: $(basename "$WHEEL_A")"
SHA_A="$(sha256sum "$WHEEL_A" | cut -d' ' -f1)"
SHA_B="$(sha256sum "$WHEEL_B" | cut -d' ' -f1)"
[ "$SHA_A" = "$SHA_B" ] || fail "wheel builds diverge: $SHA_A != $SHA_B"
cp "$WHEEL_A" "$EVIDENCE/candidate.whl"
echo "wheel reproducible: $SHA_A"

# --- 2. offline wheelhouse from the hashed locks ----------------------------
WH="$EVIDENCE/wheelhouse"
mkdir -p "$WH"
if [ -n "${F42_WHEELHOUSE:-}" ]; then
  find "$F42_WHEELHOUSE" -maxdepth 1 -type f -name '*.whl' -exec cp -l -t "$WH" -- {} + \
    || find "$F42_WHEELHOUSE" -maxdepth 1 -type f -name '*.whl' -exec cp -t "$WH" -- {} +
else
  echo "Provisioning the wheelhouse from the hashed runtime locks"
for minor in 311 312; do
  pyver="3.11"
  [ "$minor" = "312" ] && pyver="3.12"
  if [ ! -x "$EVIDENCE/venv$minor/bin/python" ]; then
    uv venv --seed --python "$pyver" "$EVIDENCE/venv$minor" \
      > "$EVIDENCE/logs/venv$minor.log" 2>&1 || fail "venv $minor creation failed"
  fi
  "$EVIDENCE/venv$minor/bin/python" -m pip download --require-hashes --no-deps \
    -r "requirements-runtime-py${minor}.lock" --dest "$WH" \
    >> "$EVIDENCE/logs/wheelhouse.log" 2>&1 \
    || fail "wheelhouse download failed for py$minor (see logs/wheelhouse.log)"
done
fi
"$PY" - "$WH" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, "scripts")
import release42
wh = Path(sys.argv[1])
for minor in (311, 312):
    release42.verify_lock_artifacts(wh, release42.parse_lock(f"requirements-runtime-py{minor}.lock"))
print("wheelhouse matches both runtime locks")
PY

# --- 3. cold installs on CPython 3.11 and 3.12 -------------------------------
for minor in 311 312; do
  pyver="3.${minor#311}"
  [ "$minor" = "312" ] && pyver="3.12" || pyver="3.11"
  venv="$EVIDENCE/venv$minor"
  run_dir="$EVIDENCE/coldrun$minor"
  mkdir -p "$run_dir"
  rm -rf "$venv"
  uv venv --seed --python "$pyver" "$venv" >> "$EVIDENCE/logs/venv$minor.log" 2>&1 \
    || fail "venv $minor creation failed"
  "$venv/bin/python" -m pip install -q --no-index --find-links "$WH" \
      --require-hashes -r "requirements-runtime-py${minor}.lock" \
      --report "$EVIDENCE/logs/installed-py$minor.json" \
      >> "$EVIDENCE/logs/venv$minor.log" 2>&1 \
    || fail "runtime install $minor failed (offline)"
  "$venv/bin/python" -m pip install -q --no-index --no-deps "$WHEEL_A" \
      >> "$EVIDENCE/logs/venv$minor.log" 2>&1 \
    || fail "candidate install $minor failed"
  (cd "$run_dir" && "$venv/bin/axiom" --version) \
    | grep -q "axiom ${VERSION}" || fail "version mismatch on $minor"
  origin="$(cd "$run_dir" && "$venv/bin/python" -c \
      "import axiomc; print(axiomc.__file__)")"
  case "$origin" in "$venv"*) ;; *) fail "import origin outside venv $minor: $origin";; esac
  (cd "$run_dir" && uv pip check --python "$venv/bin/python" \
      > "$EVIDENCE/logs/pipcheck$minor.log" 2>&1) \
    || fail "pip check $minor failed"
  "$venv/bin/python" -B - "$(dirname "$origin")" <<'PY311'
import ast
from pathlib import Path
import sys
for path in Path(sys.argv[1]).rglob("*.py"):
    ast.parse(path.read_text(encoding="utf-8"), str(path))
PY311
  installed_data="$(dirname "$origin")/data"
  for fixture in input expected negative; do
    cp "$installed_data/stdlib-example-$fixture.txt" "$run_dir/$fixture.txt"
    cmp "$run_dir/$fixture.txt" "examples/fubu_phase42/$fixture.txt" || fail "installed fixture diverges"
  done
  (cd "$run_dir" && "$venv/bin/python" -m axiomc.stdlib_example input.txt) \
    > "$run_dir/out.txt" || fail "installed example failed on $minor"
  diff "$run_dir/out.txt" "$run_dir/expected.txt" || fail "installed example output diverges"
  if (cd "$run_dir" && "$venv/bin/python" -m axiomc.stdlib_example negative.txt) \
      >"$EVIDENCE/logs/example-negative-$minor.out" 2>"$EVIDENCE/logs/example-negative-$minor.log"; then
    fail "installed example accepted invalid decimal on $minor"
  else
    [ "$?" = 2 ] && grep -q INVALID_DECIMAL "$EVIDENCE/logs/example-negative-$minor.log" \
      && [ ! -s "$EVIDENCE/logs/example-negative-$minor.out" ] || fail "negative example diagnostics differ"
  fi
  (cd "$run_dir" && "$venv/bin/python" "$ROOT/scripts/f42_workspace_check.py" f40-package) \
    >"$EVIDENCE/logs/workspace-$minor.json" || fail "installed offline workspace build failed on $minor"
  for capsule in "$installed_data"/stdlib_*.ax; do
    name="$(basename "$capsule" .ax)"
    (cd "$run_dir" && "$venv/bin/axiom" oracle check "$capsule" --json) \
      >"$EVIDENCE/logs/vc-$name-$minor.json" || fail "VC check failed for $name on $minor"
  done
  if [ "$minor" = 312 ]; then
    capsule="$installed_data/stdlib_decimal_add.ax"
    (cd "$run_dir" && "$venv/bin/axiom" run "$capsule" --ints 120,80) \
      >"$EVIDENCE/logs/installed-c11.log" || fail "installed C11 run failed"
    (cd "$run_dir" && "$venv/bin/axiom" build --target wasm "$capsule" -o stdlib-decimal.wasm \
      && "$venv/bin/axiom" run --target wasm "$capsule" --ints 120,80) \
      >"$EVIDENCE/logs/installed-wasm.log" || fail "installed Wasm run failed"
    "$PY" - "$run_dir/stdlib-decimal.wasm" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, "scripts")
import release42
release42.require_pure_wasm(Path(sys.argv[1]).read_bytes())
PY
    for target in c11 wasm; do
      grep -q 'OK(value=200' "$EVIDENCE/logs/installed-$target.log" || fail "installed $target result differs"
    done
  fi
  echo "cold install $minor OK"
done

"$PY" - <<'PY'
import json, os, sys
from pathlib import Path
sys.path.insert(0, "scripts")
import release42
logs = Path(os.environ["F42_EVIDENCE"]) / "logs"
receipts = sorted(logs.glob("vc-*-311.json"))
assert len(receipts) == 6
for left in receipts:
    right = left.with_name(left.name.replace("-311.json", "-312.json"))
    results = [json.loads(path.read_text()) for path in (left,right)]
    assert all(result["verification_status"] == "PROVED"
               and result["receipt"]["obligations"] for result in results), left.name
    release42.assert_vc_equal(*results)
a,b = (json.loads((logs / f"workspace-{minor}.json").read_text()) for minor in (311,312))
assert a == b and a["built"] == "BUILT", (a,b)
print("six VC projections and the offline stdlib package agree on 3.11 / 3.12")
PY

# Missing-artifact negative: an incomplete mirror refuses explicitly.
WH_MISS="$EVIDENCE/wheelhouse-missing"
rm -rf "$WH_MISS"
cp -al "$WH" "$WH_MISS" 2>/dev/null || cp -r "$WH" "$WH_MISS"
rm -f "$WH_MISS"/z3_solver-*.whl "$WH_MISS"/z3*.whl
rm -rf "$EVIDENCE/venv-missing"
uv venv --seed --python 3.12 "$EVIDENCE/venv-missing" >"$EVIDENCE/logs/venv-missing.log" 2>&1 \
  || fail "negative control venv could not start"
if "$EVIDENCE/venv-missing/bin/python" -m pip install -q --no-index \
    --find-links "$WH_MISS" --require-hashes -r requirements-runtime-py312.lock \
    >>"$EVIDENCE/logs/venv-missing.log" 2>&1; then
  fail "install unexpectedly succeeded with a missing artifact"
fi
grep -Eqi 'No matching distribution found for z3-solver' "$EVIDENCE/logs/venv-missing.log" \
  || fail "missing-artifact control did not identify z3-solver"
echo "missing-artifact refusal OK"

# --- 4. OCI image: build twice, normalize, compare, run offline -------------
for side in a b; do
  CTX="$EVIDENCE/oci-context-$side"
  rm -rf "$CTX"
  mkdir -p "$CTX"
  cp -al "$WH" "$CTX/wheelhouse" 2>/dev/null || cp -r "$WH" "$CTX/wheelhouse"
  cp requirements-runtime-py312.lock "$CTX/"
  cp "$WHEEL_A" "$CTX/$WHEEL_NAME"
  docker build --platform linux/amd64 --no-cache --network none --pull=false \
    --build-arg WHEEL_NAME="$WHEEL_NAME" -f Dockerfile.f42 -t "axiom0:${VERSION}-$side" "$CTX" \
    > "$EVIDENCE/logs/oci-build-$side.log" 2>&1 || fail "OCI build $side failed"
  docker create --name "axiom0y-$side" "axiom0:${VERSION}-$side" >/dev/null
  docker export "axiom0y-$side" > "$EVIDENCE/fs-$side.tar"
  docker rm "axiom0y-$side" >/dev/null
done
"$PY" - <<PY
import json, sys
sys.path.insert(0, "scripts")
import release42
from pathlib import Path
ev = Path("$EVIDENCE")
a = release42.normalize_image_tar(ev / "fs-a.tar", ev / "axiom0-oci-a.tar",
                                  int("$EPOCH"), "axiom0:${VERSION}")
b = release42.normalize_image_tar(ev / "fs-b.tar", ev / "axiom0-oci-b.tar",
                                  int("$EPOCH"), "axiom0:${VERSION}")
assert a == b, f"normalized OCI digests diverge: {a} != {b}"
(ev / "oci-digests.json").write_text(json.dumps(a, indent=2) + "\n")
print("OCI normalized digests identical:", a["manifest_digest"][:19])
PY
docker load -i "$EVIDENCE/axiom0-oci-a.tar" > "$EVIDENCE/logs/oci-load.log" 2>&1 \
  || fail "docker load failed"
# Daemon tag resolution for normalized-OCI loads can miss the loaded
# tag; retag by image ID so the offline runs below are deterministic.
OCI_IMG_ID="$(docker images -q "$OCI_TAG" | head -1)"
[ -n "$OCI_IMG_ID" ] || fail "loaded OCI image id not found for $OCI_TAG"
docker tag "$OCI_IMG_ID" "${OCI_TAG}-loaded" >/dev/null \
  || fail "OCI retag failed"
OCI_RUN_TAG="${OCI_TAG}-loaded"
mkdir -p "$EVIDENCE/oci-data"
cp examples/fubu_phase42/input.txt "$EVIDENCE/oci-data/input.txt"
chmod 755 "$EVIDENCE/oci-data"
chmod 644 "$EVIDENCE/oci-data/input.txt"
docker run --rm --network none --user 65534:65534 -v "$EVIDENCE/oci-data:/data:ro" \
    -w /data "$OCI_RUN_TAG" --version > "$EVIDENCE/logs/oci-version.log" 2>&1 \
  || fail "OCI axiom --version failed"
grep -q "axiom ${VERSION}" "$EVIDENCE/logs/oci-version.log" || fail "OCI version mismatch"
docker run --rm --network none --user 65534:65534 -v "$EVIDENCE/oci-data:/data:ro" \
    --entrypoint python -w /data "$OCI_RUN_TAG" -m axiomc.stdlib_example \
    /data/input.txt > "$EVIDENCE/logs/oci-example.log" 2>&1 \
  || fail "OCI example failed"
diff "$EVIDENCE/logs/oci-example.log" examples/fubu_phase42/expected.txt \
  || fail "OCI example output diverges"
echo "OCI offline run OK"

# --- 5. F41 -> F42 compat: install previous, upgrade, restore back ----------
COMPAT="$EVIDENCE/compat"
mkdir -p "$COMPAT"
rm -rf "$COMPAT/base" "$COMPAT/backup" "$COMPAT/backup-tampered" \
  "$COMPAT/upgraded" "$COMPAT/restored" "$COMPAT/ws-tampered" \
  "$COMPAT/backup.manifest.json"
rm -rf "$COMPAT/oldsrc"
mkdir -p "$COMPAT/oldsrc"
git archive cc507f1028b4be0171b2b621437d035e011a942a | tar -x -C "$COMPAT/oldsrc"
OLD_EPOCH="$(git show -s --format=%ct cc507f1028b4be0171b2b621437d035e011a942a)"
(cd "$COMPAT/oldsrc" && PIP_NO_INDEX=1 SOURCE_DATE_EPOCH="$OLD_EPOCH" "$PY" -m pip wheel \
    --no-build-isolation --no-deps -w "$COMPAT/old-dist" . \
    > "$EVIDENCE/logs/old-wheel.log" 2>&1) || fail "previous wheel build failed"
OLD_WHEEL="$(ls "$COMPAT"/old-dist/axiom0-*.whl)"
rm -rf "$COMPAT/venv"
uv venv --seed --python 3.12 "$COMPAT/venv" > "$EVIDENCE/logs/compat-venv.log" 2>&1 \
  || fail "compat venv creation failed"
"$COMPAT/venv/bin/python" -m pip install -q --no-index --find-links "$WH" \
    --require-hashes -r requirements-runtime-py312.lock \
  >> "$EVIDENCE/logs/compat-venv.log" 2>&1 || fail "compat runtime install failed"
"$COMPAT/venv/bin/python" -m pip install -q --no-index --no-deps "$OLD_WHEEL" \
  >> "$EVIDENCE/logs/compat-venv.log" 2>&1 || fail "previous wheel install failed"
"$COMPAT/venv/bin/python" scripts/f42_compat_check.py setup-old "$COMPAT/base" \
  > "$EVIDENCE/logs/compat-setup.log" 2>&1 || fail "compat setup failed"
"$COMPAT/venv/bin/python" scripts/f42_compat_check.py backup \
  "$COMPAT/base" "$COMPAT/backup" >> "$EVIDENCE/logs/compat-setup.log" 2>&1 \
  || fail "compat backup failed"
# Tampered backup must refuse restore before copying anything.
cp -a "$COMPAT/backup" "$COMPAT/backup-tampered"
printf 'X' >> "$COMPAT/backup-tampered/ws/.axiom/host/ledger.sqlite3"
if "$COMPAT/venv/bin/python" scripts/f42_compat_check.py restore \
     "$COMPAT/backup-tampered" "$COMPAT/backup.manifest.json" \
     "$COMPAT/ws-tampered" > "$EVIDENCE/logs/compat-tamper.log" 2>&1; then
  fail "tampered backup unexpectedly restored"
fi
[ ! -e "$COMPAT/ws-tampered" ] || fail "tampered restore created destination"
"$COMPAT/venv/bin/python" -m pip install -q --no-index --no-deps \
    --force-reinstall "$WHEEL_A" \
  >> "$EVIDENCE/logs/compat-venv.log" 2>&1 || fail "candidate upgrade failed"
"$COMPAT/venv/bin/python" scripts/f42_compat_check.py restore \
    "$COMPAT/backup" "$COMPAT/backup.manifest.json" "$COMPAT/upgraded" \
  > "$EVIDENCE/logs/compat-upgrade.log" 2>&1 || fail "verified restore failed"
"$COMPAT/venv/bin/python" scripts/f42_compat_check.py verify \
    "$COMPAT/upgraded/ws" "$COMPAT/upgraded/policy.json" \
    "$COMPAT/upgraded/host-policy.json" k-7 \
  >> "$EVIDENCE/logs/compat-upgrade.log" 2>&1 || fail "upgraded verify failed"
grep -q "COMPLETED" "$EVIDENCE/logs/compat-upgrade.log" || fail "upgraded state not COMPLETED"
"$COMPAT/venv/bin/python" -m pip install -q --no-index --no-deps \
    --force-reinstall "$OLD_WHEEL" \
  >> "$EVIDENCE/logs/compat-venv.log" 2>&1 || fail "previous wheel reinstall failed"
"$COMPAT/venv/bin/python" scripts/f42_compat_check.py restore \
    "$COMPAT/backup" "$COMPAT/backup.manifest.json" "$COMPAT/restored" \
  > "$EVIDENCE/logs/compat-restore.log" 2>&1 || fail "restore-back failed"
"$COMPAT/venv/bin/python" scripts/f42_compat_check.py verify \
    "$COMPAT/restored/ws" "$COMPAT/restored/policy.json" \
    "$COMPAT/restored/host-policy.json" k-7 \
  >> "$EVIDENCE/logs/compat-restore.log" 2>&1 || fail "restored verify failed"
grep -q "COMPLETED" "$EVIDENCE/logs/compat-restore.log" || fail "restored state not COMPLETED"
echo "compat upgrade/restore OK"

# --- 6. SBOM + provenance ------------------------------------------------------
"$PY" - <<'PY'
import hashlib, json, os, sys
sys.path.insert(0, "scripts")
import release42
from pathlib import Path
ev = Path(os.environ.get("F42_EVIDENCE",
                         str(Path.home() / "axiom-f42-tmp" / "evidence42")))
import subprocess
head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                      text=True, check=True).stdout.strip()
tree = subprocess.run(["git", "rev-parse", "HEAD^{tree}"], capture_output=True,
                      text=True, check=True).stdout.strip()
epoch = int(subprocess.run(["git", "show", "-s", "--format=%ct", "HEAD"],
                           capture_output=True, text=True, check=True).stdout)
import datetime
created = datetime.datetime.fromtimestamp(
    epoch, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
wheel = next((ev / "dist-a").glob("axiom0-*.whl"))
mirror = ev / "wheelhouse"
from urllib.parse import unquote, urlsplit
for minor in (311, 312):
    lock = release42.parse_lock(f"requirements-runtime-py{minor}.lock")
    report = json.loads((ev / "logs" / f"installed-py{minor}.json").read_text())
    wh = ev / f"wheelhouse-py{minor}-selected"
    wh.mkdir(exist_ok=True)
    for item in report["install"]:
        source = item["download_info"]
        filename = Path(unquote(urlsplit(source["url"]).path)).name
        assert release42.sha256_file(mirror / filename) == source["archive_info"]["hashes"]["sha256"]
        if not (wh / filename).exists():
            os.link(mirror / filename, wh / filename)
    release42.verify_lock_artifacts(wh, lock)
    sbom = release42.generate_sbom(wheel, wh, head, tree, created, os.environ["VERSION"], lock_entries=lock)
    sbom["documentNamespace"] += f"/py{minor}"
    release42.verify_sbom_matches_wheelhouse(sbom, wh)
    sbom_path = ev / ("sbom.spdx.json" if minor == 312 else "sbom-py311.spdx.json")
    sbom_path.write_text(json.dumps(sbom, indent=2) + "\n")
oci = json.loads((ev / "oci-digests.json").read_text())
manifest = release42.generate_provenance(
    source_commit=head, source_tree=tree, candidate_version=os.environ["VERSION"],
    wheel_path=wheel, wheelhouse_dir=wh, lock_entries=lock,
    receipts={path.relative_to(ev).as_posix(): release42.sha256_file(path)
              for path in sorted((ev / "logs").glob("*.json"))},
    oci_manifest_digest="sha256:" + oci["manifest_digest"],
    oci_config_digest="sha256:" + oci["config_digest"],
    oci_layer_digests=["sha256:" + d for d in oci["layer_digests"]])
manifest["sbom_sha256"] = hashlib.sha256(sbom_path.read_bytes()).hexdigest()
manifest_path = ev / "provenance.json"
manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
release42.verify_provenance(manifest, wheel, wh, sbom_path,
    source={"commit": head, "tree": tree},
    oci_path=ev / "axiom0-oci-a.tar", receipt_root=ev)
bad = json.loads(json.dumps(manifest))
bad["candidate"]["wheel_sha256"] = "0" * 64
try:
    release42.verify_provenance(bad, wheel, wh, sbom_path)
except ValueError:
    pass
else:
    raise SystemExit("tampered provenance unexpectedly verified")
print("SBOM + provenance verified OK")
PY

# --- 7. dedicated suite ---------------------------------------------------------
"$PY" -B -m unittest tests.adversarial.test_phase42_stdlib_release_suite \
  > "$EVIDENCE/logs/suite.log" 2>&1 || fail "dedicated suite failed (see logs/suite.log)"
tail -3 "$EVIDENCE/logs/suite.log"

(cd "$EVIDENCE" && find logs -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > logs.sha256)
[ "$(git rev-parse HEAD)" = "$HEAD" ] && [ -z "$(git status --porcelain)" ] \
  || fail "release source changed during the gate"
echo "check_phase42: ALL GATES PASS (evidence in $EVIDENCE)"
