# GitHub Actions CI/CD Documentation

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Workflow File:** `.github/workflows/ci.yml`
- **Remote Execution Status:** Locally configured and validated; **not yet executed on GitHub** (no remote repository configured yet).

---

## 1. Workflow Overview

A single focused workflow (`.github/workflows/ci.yml`) is used instead of a separate `code-quality.yml`, because the project intentionally keeps zero extra linting dependencies beyond `requirements.txt`.

| Setting | Value |
| :--- | :--- |
| **Triggers** | `push` to `main`, `pull_request` targeting `main`, `workflow_dispatch` |
| **Permissions** | `contents: read` (minimal read-only) |
| **Runner** | `ubuntu-latest` (`timeout-minutes: 10`) |
| **Python Version** | `3.11` via `actions/setup-python@v5` with `pip` cache |
| **Secrets / Hardware** | None required (no `.env`, no ESP32/PZEM hardware, no external MQTT broker) |

## 2. Checks Executed

1. **Checkout:** `actions/checkout@v4`
2. **Python & Cache Setup:** `actions/setup-python@v5` (`python-version: "3.11"`, `cache: "pip"`)
3. **Dependency Installation:** `python -m pip install --upgrade pip` and `python -m pip install -r requirements.txt`
4. **Compilation Check:** `python -m compileall -q backend dashboard python_simulation tests`
5. **Automated Test Suite:** `python -m pytest -v` (fails the workflow if any test fails)

## 3. Inspecting Failed Runs & Troubleshooting

- **Viewing Logs:** On GitHub, open the **Actions** tab, select the failed **CI** run, and expand the failing step (`Run Python compilation check` or `Run automated test suite`).
- **Dependency Install Failure:** Confirm `requirements.txt` version bounds match Python 3.11 wheels.
- **Test Failure on Linux:** Verify tests do not rely on Windows-only path separators (`\` vs. `pathlib.Path`) or local untracked files (`.env`, `data/*.db`).
- **Reproduce Locally:**
  ```powershell
  .\.venv\Scripts\python.exe -m compileall -q backend dashboard python_simulation tests
  .\.venv\Scripts\python.exe -m pytest -v
  ```
