# Native regression evidence, 2026-12-11

Windows 11 build 26300 and Ubuntu 24.04.5 x86-64 both used CPython 3.14.7 and the dependency lock in this delivery. The Linux suite ran as uid 1000 inside the dedicated WSL2 Ubuntu guest from the allowlisted source and evidence archive. The installed wheel, Chromium, systemd, native host probes and SSH journey have separate receipts in this directory. The aggregate regression logs contain test progress and counts.

The Ubuntu Base image SHA-256 was `e77b6f10c2590cef872b33ee9f635a0e3fd1f57fb074c0e52b5c7f56147a0c86`. GnuPG verified the image digest manifest against the Canonical CD Image signing fingerprint `843938DF228D22F7B3742BC0D94AA3F0EFE21092`. The guest was created by importing that image into a dedicated local WSL2 distribution, with a separate ordinary account for product commands and tests. The checks exercise Linux processes, permissions, loopback network and filesystem semantics on this kernel. [Ubuntu image](https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/) · [WSL import](https://learn.microsoft.com/windows/wsl/use-custom-distro)

## Failure and repair

The first complete Linux diagnostic returned **7 failed, 3,182 passed, 14 skipped and 41 fixture setup errors** in 455.33 seconds. This was a development snapshot while repairs were in progress.

| Affected behavior | Diagnosis and retest |
|---|---|
| Capture watchdog and two missing-scrubber cases | Legacy network identity discovery consumed the callback budget before the durable marker. New or already-current bindings avoid it. The two scrubber fixtures now exercise production scrubber failure while retaining their separate synthetic storage authorization. Hook, ingest, spool and Linux adapter suites passed 201 cases. The actual 0.3-second watchdog case then passed six more subprocess runs. |
| Replay setup and explicit-root database checks | A module-scope synthetic fixture initialized before its function-scope temporary-storage authorization. Linux also correctly checks protection for explicit storage roots. Scoped the fixture to temporary storage and asserted the production refusal. Replay and database tests passed 124 cases, one Windows case skipped. |
| CLI doctor and capture install | The Linux doctor reported actual storage state instead of the old macOS-only text. An early Linux encryption failure escaped the command error handler. Fixed the handler and verified an unprotected destination is refused before writes. |
| Git ignore coverage in a fresh source bundle | The companion lacked the project's `.gitignore`, causing a test to fail outside the original checkout. Included the original file in the allowlist and retested from the companion. |

The next complete Linux diagnostic passed 3,253 cases with 14 skipped in 418.07 seconds. Subsequent subscription credential-store checks had their own positive and negative controls. The shipping version then ran the entire suite again. See the full [Windows output](windows-final-regression.txt) and [Linux output](linux-final-regression.txt).

## Reproduction

Extract the source companion outside an existing project. Run `uv sync --locked --python 3.14` and `uv run --locked python -m pytest -q --tb=line`. For the installed product, separately extract the install bundle, then run `uv run --no-project --python 3.14 verify_release.py --install`. The verifier inspects the bytes of all 110 runtime files. Host and system integration procedures are in [HEADLESS-VALIDATION.md](HEADLESS-VALIDATION.md) and the [acceptance matrix](../../docs/ACCEPTANCE.md).
