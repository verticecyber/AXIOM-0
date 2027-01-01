"""Phase 42 (AX-STDLIB-RELEASE): minimal library, installed example,
formal receipts, wheel/SBOM/provenance mechanics and target smokes.

Heavy distribution flows (cold installs in clean 3.11/3.12 venvs, OCI
build/run, F41 compat restore) live in scripts/check_phase42.sh;
this suite covers the library contract, the proved capsules, VC
comparison, wheel contents and the backup/provenance verifiers with
real subprocesses and disposable fixtures only.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import tomllib as _tomllib
_EXPECTED_VERSION = _tomllib.load(open(ROOT / "pyproject.toml", "rb"))["project"]["version"]

sys.path.insert(0, str(ROOT))

from axiomc import stdlib_runtime as sr


def _load_release42():
    spec = importlib.util.spec_from_file_location(
        "release42", str(ROOT / "scripts" / "release42.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


release42 = _load_release42()
DATA = ROOT / "axiomc" / "data"
EXAMPLES = ROOT / "examples" / "fubu_phase42"
CAPSULES = ["stdlib_slice_range.ax", "stdlib_buffer_advance.ax",
            "stdlib_queue_push.ax", "stdlib_queue_pop.ax",
            "stdlib_decimal_add.ax", "stdlib_decimal_sub.ax"]


def _cli(args, cwd=None, env_extra=None, timeout=180):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if env_extra:
        env.update(env_extra)
    return subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", *args],
                          cwd=str(cwd or ROOT), env=env,
                          capture_output=True, text=True, timeout=timeout)


class TestPhase42Stdlib(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="f42-case-")
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def assertStdlib(self, code, fn, *args):
        with self.assertRaises(sr.StdlibError) as cm:
            fn(*args)
        self.assertEqual(cm.exception.code, code)

    # -- components ---------------------------------------------------------
    def test_slice_boundaries_and_lifetime(self):
        self.assertStdlib("BOUNDS", sr.BytesOwner, b"x" * 33)
        owner = sr.BytesOwner(b"0123456789abcdef" * 2)
        self.assertEqual(len(owner), 32)
        empty_end = owner.view(32, 0)
        self.assertEqual(len(empty_end), 0)
        self.assertStdlib("BOUNDS", empty_end.read, 0)
        view = owner.view(30, 2)
        self.assertEqual(view.read(0), ord("e"))
        self.assertEqual(view.bytes(), b"ef")
        # The underlying owner has another byte at this index.
        self.assertStdlib("BOUNDS", owner.view(1, 2).read, 2)
        self.assertStdlib("BOUNDS", view.read, 2)
        self.assertStdlib("BOUNDS", view.read, -1)
        self.assertStdlib("BOUNDS", owner.view, 31, 2)
        self.assertStdlib("BOUNDS", owner.view, 33, 0)
        self.assertStdlib("BOUNDS", owner.view, -1, 0)
        self.assertStdlib("BOUNDS", owner.view, 0, 33)
        self.assertStdlib("BOUNDS", owner.view, True, 0)
        self.assertEqual(view.bytes(), b"ef")  # refusals changed nothing
        owner.release()
        self.assertStdlib("STALE_SLICE", view.read, 0)
        self.assertStdlib("STALE_SLICE", view.bytes)
        self.assertStdlib("STALE_SLICE", owner.view, 0, 1)

    def test_buffer_capacity_preserved_on_refusal(self):
        buf = sr.Buffer()
        buf.append(b"a" * 30)
        self.assertEqual(buf.used(), 30)
        self.assertStdlib("FULL", buf.append, b"bbb")
        self.assertEqual(buf.get_bytes(), b"a" * 30)
        buf.append(b"bc")
        self.assertEqual(buf.used(), 32)
        self.assertEqual(buf.get_bytes(), b"a" * 30 + b"bc")
        self.assertStdlib("FULL", buf.append, b"x" * 33)
        self.assertStdlib("FULL", buf.append, b"y")
        self.assertEqual(buf.get_bytes(), b"a" * 30 + b"bc")
        empty = sr.Buffer()
        empty.append(b"")
        self.assertEqual(empty.used(), 0)

    def test_queue_wrap_and_distinct_errors(self):
        q = sr.Queue()
        self.assertStdlib("EMPTY", q.pop)
        for i in range(1, 9):
            q.push(i, i * 100)
        self.assertEqual(len(q), 8)
        self.assertStdlib("FULL", q.push, 9, 900)
        self.assertEqual(len(q), 8)  # refusal consumed no position
        self.assertEqual(q.pop(), (1, 100))
        q.push(9, 900)
        self.assertStdlib("FULL", q.push, 10, 1000)
        seen = [q.pop() for _ in range(8)]
        self.assertEqual(seen, [(i, i * 100) for i in range(2, 10)])
        self.assertStdlib("EMPTY", q.pop)
        # Second wrap cycle preserves FIFO order.
        for i in range(20, 28):
            q.push(i, i)
        self.assertEqual([q.pop()[0] for _ in range(8)], list(range(20, 28)))

    def test_map_full_update_and_missing(self):
        m = sr.FixedMap()
        self.assertStdlib("NOT_FOUND", m.get, 7)
        for i in range(8):
            m.put(i, i + 100)
        m.put(3, 999)  # occupied update works while full
        self.assertEqual(m.get(3), 999)
        self.assertStdlib("FULL", m.put, 8, 800)
        self.assertStdlib("NOT_FOUND", m.get, 8)
        self.assertEqual(len(m), 8)
        self.assertStdlib("BOUNDS", m.put, -1, 1)
        self.assertStdlib("BOUNDS", m.put, 2147483648, 1)
        self.assertStdlib("BOUNDS", m.get, True)
        self.assertEqual(m.keys(), list(range(8)))

    def test_decimal_parse_format_arithmetic(self):
        valid = {"1.20": 120, "-0.20": -20, "0.00": 0, "0.01": 1,
                 "92233720368547758.07": 9223372036854775807,
                 "-92233720368547758.08": -9223372036854775808}
        for text, cents in valid.items():
            self.assertEqual(sr.parse_cents(text), cents, text)
            self.assertEqual(sr.format_cents(cents), text, text)
        for bad in ("-0.00", "+1.00", " 1.00", "1.00 ", "1.0", "1.000",
                    "01.00", "1e2", "1,00", "", "-", ".10",
                    "92233720368547758.08", "-92233720368547758.09", "99999999999999999999.99"):
            self.assertStdlib("INVALID_DECIMAL", sr.parse_cents, bad)
        self.assertStdlib("INVALID_DECIMAL", sr.parse_cents, "9" * 5000 + ".00")
        self.assertStdlib("INVALID_DECIMAL", sr.parse_cents, 120)
        self.assertEqual(sr.dec_add(120, 80), 200)
        self.assertEqual(sr.dec_sub(200, 80), 120)
        self.assertEqual(sr.dec_add(4000000000000000000, 4000000000000000000),
                         8000000000000000000)
        self.assertStdlib("OVERFLOW", sr.dec_add, 9223372036854775807, 1)
        self.assertStdlib("OVERFLOW", sr.dec_sub, -9223372036854775808, 1)
        self.assertStdlib("INVALID_DECIMAL", sr.dec_add, True, 1)
        self.assertStdlib("INVALID_DECIMAL", sr.format_cents, "1.20")
        self.assertStdlib("OVERFLOW", sr.format_cents, 9223372036854775808)

    # -- example --------------------------------------------------------------
    def test_example_fixtures(self):
        env = {"PYTHONPATH": str(ROOT)}
        ok = subprocess.run(
            [sys.executable, "-B", "-m", "axiomc.stdlib_example",
             str(EXAMPLES / "input.txt")],
            cwd=str(self.base), env={**os.environ, **env},
            capture_output=True, text=True, timeout=60)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(ok.stdout, (EXAMPLES / "expected.txt").read_text())
        bad = subprocess.run(
            [sys.executable, "-B", "-m", "axiomc.stdlib_example",
             str(EXAMPLES / "negative.txt")],
            cwd=str(self.base), env={**os.environ, **env},
            capture_output=True, text=True, timeout=60)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("INVALID_DECIMAL", bad.stderr)
        self.assertEqual(bad.stdout, "")
        # Longer stream (many 32-byte chunks) consolidates correctly.
        many = self.base / "many.txt"
        lines = "".join(f"{i % 5},{i}.00\n" for i in range(1, 41))
        many.write_text(lines)
        out = subprocess.run(
            [sys.executable, "-B", "-m", "axiomc.stdlib_example", str(many)],
            cwd=str(self.base), env={**os.environ, **env},
            capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        expected_lines = []
        total = 0
        for key in range(5):
            s = sum(i * 100 for i in range(1, 41) if i % 5 == key)
            total += s
            expected_lines.append(f"{key} = {sr.format_cents(s)}")
        expected_lines.append(f"total = {sr.format_cents(total)}")
        self.assertEqual(out.stdout, "\n".join(expected_lines) + "\n")

    # -- proofs ---------------------------------------------------------------
    def test_capsule_proofs_and_false_post_refutation(self):
        for fname in CAPSULES:
            out = _cli(["oracle", "check", str(DATA / fname), "--json"])
            doc = json.loads(out.stdout)
            self.assertEqual(doc["status"], "VERIFIED", (fname, doc))
            self.assertEqual(doc["verification_status"], "PROVED", fname)
            receipt = doc["receipt"]
            self.assertTrue(receipt["obligations"], fname)
            self.assertEqual(receipt["source_sha256"],
                             hashlib.sha256((DATA / fname).read_bytes()).hexdigest())
        bad = self.base / "false_post.ax"
        bad.write_text((DATA / "stdlib_decimal_add.ax").read_text().replace(
            "POST: OUT == a + b", "POST: OUT == a + b + 1"), encoding="utf-8")
        out = _cli(["oracle", "check", str(bad), "--json"])
        doc = json.loads(out.stdout)
        self.assertEqual(doc["status"], "REFUTED", doc)
        self.assertEqual(doc["diagnostic"]["code"], "VERIFIER_REJECTED")
        self.assertIsNotNone(doc["diagnostic"].get("witness"))

    def test_vc_projection_compare_and_tamper(self):
        def check(path):
            result = _cli(["oracle", "check", str(path), "--json"])
            return json.loads(result.stdout)

        src = DATA / "stdlib_slice_range.ax"
        first = check(src)
        second = check(src)
        release42.assert_vc_equal(first, second)
        tampered = json.loads(json.dumps(first))
        tampered["receipt"]["obligations"][0]["smt2_sha256"] = "0" * 64
        with self.assertRaises(ValueError) as cm:
            release42.assert_vc_equal(first, tampered)
        self.assertIn("seq 0", str(cm.exception))
        tampered = json.loads(json.dumps(first))
        tampered["receipt"]["obligations"].pop()
        with self.assertRaisesRegex(ValueError, "obligation count"):
            release42.assert_vc_equal(first, tampered)

    # -- targets ----------------------------------------------------------------
    def test_targets_c11_wasm_and_capability_refusal(self):
        capsule = DATA / "stdlib_decimal_add.ax"
        wasm_path = self.base / "dec.wasm"
        out = _cli(["build", "--target", "wasm", str(capsule), "-o", str(wasm_path)],
                   timeout=300)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("WASM 1.0 MODULE BUILT", out.stdout)
        self.assertTrue(wasm_path.is_file())
        release42.require_pure_wasm(wasm_path.read_bytes())
        out = _cli(["run", "--target", "wasm", str(capsule), "--ints", "120,80"],
                   timeout=300)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("OK(value=200", out.stdout)
        out = _cli(["run", str(capsule), "--ints", "120,80"], timeout=300)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("OK(value=200", out.stdout)
        from axiomc.codegen_wasm import generate_wasm_module
        from axiomc.lexer_parser import parse_l1
        from axiomc.wasm_vm import AxiomWasmVM, WasmCapabilityDeniedError
        ffi_src = (ROOT / "examples" / "capability_ffi_sqlite"
                   / "ledger_ffi.ax").read_text(encoding="utf-8")
        wart = generate_wasm_module(parse_l1(ffi_src))
        with self.assertRaisesRegex(ValueError, "outside the F42 pure profile"):
            release42.require_pure_wasm(wart.wasm_bytes)
        with self.assertRaises(WasmCapabilityDeniedError):
            AxiomWasmVM(wart.wasm_bytes, host_imports={})


class TestPhase42Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="f42-wheel-")
        cls.dist = Path(cls._tmp.name) / "dist"
        cls.dist.mkdir(parents=True)
        env = dict(os.environ)
        env["SOURCE_DATE_EPOCH"] = "0"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        out = subprocess.run(
            [sys.executable, "-B", "-m", "pip", "wheel", "--no-build-isolation",
             "--no-deps", "-w", str(cls.dist), "."],
            cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=900)
        if out.returncode != 0:
            raise AssertionError(f"wheel build failed:\n{out.stdout}\n{out.stderr}")
        cls.wheels = sorted(cls.dist.glob("axiom0-*.whl"))
        assert len(cls.wheels) == 1, cls.wheels
        cls.wheel = cls.wheels[0]

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        self._case = tempfile.TemporaryDirectory(prefix="f42-relcase-")
        self.addCleanup(self._case.cleanup)
        self.base = Path(self._case.name)

    def test_wheel_contents_and_version(self):
        self.assertEqual(self.wheel.name,
                         f"axiom0-{_EXPECTED_VERSION}-py3-none-any.whl")
        with zipfile.ZipFile(self.wheel) as zf:
            names = set(zf.namelist())
            for fname in CAPSULES:
                self.assertIn(f"axiomc/data/{fname}", names)
            self.assertIn("axiomc/stdlib_runtime.py", names)
            self.assertIn("axiomc/stdlib_example.py", names)
            self.assertIn("axiomc/host_abi.py", names)
            self.assertEqual(sum(name.startswith("axiomc/data/stdlib-package-")
                                 for name in names), 6)
            for kind in ("input", "expected", "negative"):
                self.assertEqual(zf.read(f"axiomc/data/stdlib-example-{kind}.txt"),
                                 (EXAMPLES / f"{kind}.txt").read_bytes())
            metadata = zf.read(
                [n for n in names if n.endswith(".dist-info/METADATA")][0]
            ).decode("utf-8")
        self.assertIn(f"Version: {_EXPECTED_VERSION}", metadata)

    def test_installed_tree_example_runs(self):
        install_dir = self.base / "installed"
        with zipfile.ZipFile(self.wheel) as zf:
            zf.extractall(install_dir)
        env = dict(os.environ)
        env["PYTHONPATH"] = str(install_dir)
        env.pop("PYTHONDONTWRITEBYTECODE", None)

        version = subprocess.run(
            [sys.executable, "-B", "-c",
             "import axiomc, importlib.metadata, json; "
             "print(json.dumps([axiomc.__version__, importlib.metadata.version('axiom0'), axiomc.__file__]))"],
            cwd=self.base, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(version.returncode, 0, version.stderr)
        package, metadata, origin = json.loads(version.stdout)
        self.assertEqual(package, _EXPECTED_VERSION)
        self.assertEqual(metadata, _EXPECTED_VERSION)
        self.assertTrue(Path(origin).resolve().is_relative_to(install_dir.resolve()), origin)
        cli = subprocess.run(
            [sys.executable, "-B", "-m", "axiomc.cli", "--version"],
            cwd=self.base, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(cli.returncode, 0, cli.stderr)
        self.assertEqual(cli.stdout.strip(), f"axiom {_EXPECTED_VERSION}")
        mcp = subprocess.run(
            [sys.executable, "-B", "-m", "axiomc.cli", "mcp"],
            cwd=self.base, env=env, capture_output=True, text=True, timeout=120,
            input='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n')
        self.assertEqual(mcp.returncode, 0, mcp.stderr)
        self.assertEqual(json.loads(mcp.stdout)["result"]["serverInfo"]["version"], _EXPECTED_VERSION)

        out = subprocess.run(
            [sys.executable, "-B", "-m", "axiomc.stdlib_example",
             str(EXAMPLES / "input.txt")],
            cwd=str(self.base), env=env, capture_output=True,
            text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout, (EXAMPLES / "expected.txt").read_text())

    def test_sbom_and_provenance_verify_and_tamper(self):
        wheelhouse = self.base / "wheelhouse"
        wheelhouse.mkdir()
        lock = release42.parse_lock(ROOT / "requirements-runtime-py312.lock")
        self.assertEqual(len(lock), 8)
        for entry in lock:
            (wheelhouse / f"{entry['name']}-{entry['version']}-py3-none-any.whl"
             ).write_bytes(b"fake-wheel-bytes-" + entry["name"].encode())
        sbom = release42.generate_sbom(
            self.wheel, wheelhouse, "0" * 40, "1" * 40,
            "2026-12-27T00:00:00Z", _EXPECTED_VERSION)
        sbom_path = self.base / "sbom.json"
        sbom_path.write_text(json.dumps(sbom, indent=2) + "\n")
        release42.verify_sbom_matches_wheelhouse(sbom, wheelhouse)
        manifest = release42.generate_provenance(
            source_commit="0" * 40, source_tree="1" * 40,
            candidate_version=_EXPECTED_VERSION, wheel_path=self.wheel,
            wheelhouse_dir=wheelhouse, lock_entries=[],
            oci_manifest_digest="sha256:" + "a" * 64,
            oci_config_digest="sha256:" + "b" * 64,
            oci_layer_digests=["sha256:" + "c" * 64])
        manifest["sbom_sha256"] = hashlib.sha256(
            sbom_path.read_bytes()).hexdigest()
        release42.verify_provenance(manifest, self.wheel, wheelhouse, sbom_path)
        bad = json.loads(json.dumps(manifest))
        bad["candidate"]["wheel_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            release42.verify_provenance(bad, self.wheel, wheelhouse, sbom_path)
        sbom_path.write_bytes(sbom_path.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            release42.verify_provenance(manifest, self.wheel, wheelhouse, sbom_path)

    def test_missing_or_divergent_mirror_artifact(self):
        mirror = self.base / "wheelhouse"
        mirror.mkdir()
        wheel = mirror / "required-1.0-py3-none-any.whl"
        payload = b"fixed mirror artifact"
        lock = [{"name": "required", "version": "1.0",
                 "hashes": [hashlib.sha256(payload).hexdigest()]}]
        with self.assertRaisesRegex(ValueError, "absent from wheelhouse"):
            release42.verify_lock_artifacts(mirror, lock)
        wheel.write_bytes(b"divergent wheel")
        with self.assertRaisesRegex(ValueError, "wheel hash outside lock"):
            release42.verify_lock_artifacts(mirror, lock)
        wheel.write_bytes(payload)
        release42.verify_lock_artifacts(mirror, lock)

    def test_oci_archive_and_bound_provenance(self):
        import io
        import tarfile

        exported = self.base / "rootfs.tar"
        data = b"stdlib OCI control\n"
        with tarfile.open(exported, "w") as archive:
            info = tarfile.TarInfo("example.txt")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        first = self.base / "one.oci.tar"
        second = self.base / "two.oci.tar"
        digests = release42.normalize_image_tar(exported, first, 1760000000, "axiom0:test")
        self.assertEqual(release42.normalize_image_tar(exported, second, 1760000000, "axiom0:test"), digests)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(release42.image_archive_digests(first), digests)
        mirror = self.base / "empty-mirror"
        mirror.mkdir()
        source = {"commit": "1" * 40, "tree": "2" * 40}
        sbom = release42.generate_sbom(self.wheel, mirror, source["commit"], source["tree"],
                                       "2026-12-27T00:00:00Z", _EXPECTED_VERSION)
        sbom_path = self.base / "oci-sbom.json"
        sbom_path.write_text(json.dumps(sbom))
        manifest = release42.generate_provenance(
            source_commit=source["commit"], source_tree=source["tree"], candidate_version=_EXPECTED_VERSION,
            wheel_path=self.wheel, wheelhouse_dir=mirror, lock_entries=[],
            oci_manifest_digest="sha256:" + digests["manifest_digest"],
            oci_config_digest="sha256:" + digests["config_digest"],
            oci_layer_digests=["sha256:" + digest for digest in digests["layer_digests"]])
        manifest["sbom_sha256"] = release42.sha256_file(sbom_path)
        release42.verify_provenance(manifest, self.wheel, mirror, sbom_path,
                                    source=source, oci_path=first)
        with self.assertRaisesRegex(ValueError, "source commit or tree"):
            release42.verify_provenance(manifest, self.wheel, mirror, sbom_path,
                                        source={**source, "tree": "3" * 40}, oci_path=first)
        manifest["oci"]["config_digest"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(ValueError, "OCI manifest"):
            release42.verify_provenance(manifest, self.wheel, mirror, sbom_path,
                                        source=source, oci_path=first)

    def test_backup_restore_refuses_tampered_copy(self):
        src = self.base / "state"
        (src / "sub").mkdir(parents=True)
        (src / "ledger.sqlite3").write_bytes(b"ledger-bytes")
        (src / "sub" / "peer.sqlite3").write_bytes(b"peer-bytes")
        backup = self.base / "backup"
        manifest = release42.backup_workspace(src, backup)
        self.assertEqual(sorted(manifest), ["ledger.sqlite3", "sub/peer.sqlite3"])
        release42.verify_backup(backup, manifest)
        (backup / "ledger.sqlite3").write_bytes(b"tampered!")
        with self.assertRaises(ValueError):
            release42.verify_backup(backup, manifest)
        dest = self.base / "restored"
        with self.assertRaises(ValueError):
            release42.restore_backup(backup, manifest, dest)
        self.assertFalse(dest.exists())
        backup2 = self.base / "backup2"
        manifest2 = release42.backup_workspace(src, backup2)
        release42.restore_backup(backup2, manifest2, dest)
        self.assertEqual((dest / "sub" / "peer.sqlite3").read_bytes(), b"peer-bytes")


if __name__ == "__main__":
    unittest.main()
