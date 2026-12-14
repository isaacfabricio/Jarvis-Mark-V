$ErrorActionPreference = "Stop"
$env:PYTHONPATH = (Get-Location).Path

$targets = @(
    "cerebro_api.py",
    "ciso_tools.py",
    "research_verifier.py",
    "app/services/self_healing_service.py",
    "tests/test_ciso_api_route.py",
    "tests/test_security_hardening.py"
) | Where-Object { Test-Path $_ }

if ($targets.Count -gt 0) {
    python -m py_compile @targets
}

python -m unittest discover -s tests -v
