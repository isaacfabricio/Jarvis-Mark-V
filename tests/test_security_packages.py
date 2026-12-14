import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent


def _load_pkg(pkg_name: str, folder_name: str):
    if pkg_name in sys.modules:
        return sys.modules[pkg_name]
    pkg_dir = ROOT / folder_name
    spec = importlib.util.spec_from_file_location(
        pkg_name,
        pkg_dir / "__init__.py",
        submodule_search_locations=[str(pkg_dir)],
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[pkg_name] = mod
    spec.loader.exec_module(mod)
    return mod


swf = _load_pkg("secure_web_framework", "secure-web-framework")
pl = _load_pkg("pentest_lab", "pentest-lab")
pqc = _load_pkg("post_quantum_crypto", "post-quantum-crypto")


class SecurityPackagesTests(unittest.TestCase):
    def test_secure_web_framework(self) -> None:
        limiter = swf.SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        self.assertTrue(limiter.allow("127.0.0.1", now=10.0)[0])
        self.assertTrue(limiter.allow("127.0.0.1", now=11.0)[0])
        allowed, retry_after = limiter.allow("127.0.0.1", now=12.0)
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry_after, 1)

        self.assertTrue(swf.inspect_request_target("/api/tasks")[0])
        self.assertFalse(swf.inspect_request_target("/../../etc/passwd")[0])
        self.assertEqual(swf.sanitize_text("  teste\x00  "), "teste")
        headers = swf.apply_security_headers()
        self.assertIn("X-Content-Type-Options", headers)

    def test_pentest_lab(self) -> None:
        self.assertTrue(pl.is_authorized_target("127.0.0.1"))
        self.assertFalse(pl.is_authorized_target("8.8.8.8"))

        port_res = pl.check_tcp_port("127.0.0.1", 65432, timeout=0.2)
        self.assertFalse(port_res.open)

        report = pl.generate_ciso_audit_report(ports=[65432], urls=["http://127.0.0.1:65432/health"])
        self.assertTrue(report.requires_approval_for_active_actions)
        self.assertIn("surface", report.to_dict())

    def test_post_quantum_crypto(self) -> None:
        seed = pqc.generate_pq_seed(32)
        payload = "checkpoint-jarvis-001"
        env = pqc.sign_artifact(payload, seed, key_id="k-test", context="jarvis-test")

        ok, _ = pqc.verify_artifact(payload, env, seed, context="jarvis-test")
        self.assertTrue(ok)

        ok_tampered, _ = pqc.verify_artifact("checkpoint-jarvis-999", env, seed, context="jarvis-test")
        self.assertFalse(ok_tampered)

        ok_wrong_key, _ = pqc.verify_artifact(payload, env, pqc.generate_pq_seed(32), context="jarvis-test")
        self.assertFalse(ok_wrong_key)


if __name__ == "__main__":
    unittest.main()
