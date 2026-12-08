---
name: honest-testing
description: Enforce honest, anti-tampering testing with Red-before-Green proof, real-boundary execution, and explicit NOT VERIFIED IN CI reporting.
---

# Honest Testing (Zero Fake-Green)

Use this skill whenever writing, fixing, or verifying tests in this repository.

## 1. Red-before-Green Fault Proof

- Before claiming a new or bugfix test is **Green**, prove it **Red** on the buggy state (or against a realistic mutant) so you know the test actually exercises the fault.
- Never trust a test you have never seen fail.

## 2. Anti-Tampering Hard Locks

- **Never weaken assertions** to make a failing test pass.
- **Never mock the module under test** (mock only external boundaries such as subprocesses, hardware, or network when needed).
- **Never add `.skip`, `.only`, `@unittest.skip`, `@pytest.mark.skip`, or `unittest.SkipTest`** to silence failures.
- **Never delete or rename existing passing tests** without explicit owner approval.
- **Never bypass CI gates** (`ci/check_repo.sh`, `ci/check_python.sh`, `ci/check_mutations.py`, `ci/fedora_qmllint.sh`).

## 3. Real-Boundary Tests

- Import and execute the **real** code/module under test (`ci/ci_lib.py`, `scripts/*.py`, or real `qml/**/*.js` modules executed via `node`).
- Avoid tautological assertions (`assertTrue(True)`, `assertEqual(1, 1)`) or re-implementing the logic inside the test.

## 4. `NOT VERIFIED IN CI` Escalation Rule

- If a behavior cannot be verified in headless CI (e.g., live Wayland/niri compositor rendering, popup blur, PipeWire/BlueZ/sysfs audio or battery hardware, PAM lock-screen session), explicitly mark it **`NOT VERIFIED IN CI`** instead of faking a green test.

## 5. Verification Receipt Format

Report test verification with this exact 4-line receipt:

```text
Red proof: <command/mutant that failed before the fix, or which mutant killed it>
Green proof: <exact command + pass count run after the final edit>
Untouched locks: <confirmation no assertions weakened, no skips/only added, no CI gates bypassed>
Not verified: <list of hardware/compositor behaviors marked NOT VERIFIED IN CI, or "none">
```
