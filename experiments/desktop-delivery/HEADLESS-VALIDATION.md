# Headless service and provider validation

On 2026-12-11, the foreground worker ran on Ubuntu under WSL2 using Python 3.14.7, a non-root account and an enrolled SQLCipher profile. It processed a single synthetic source, returned that source in a fresh CLI request, stopped and restarted, then served an authenticated loopback map. All eight assertions passed. [Foreground run](linux-foreground.json) · [Driver](linux_foreground.py)

A separate run used the installed shipping wheel, PID 1 systemd 255.4, and a real user manager. The packaged service owned the observed worker PID and processed an already queued event. After a manager restart, the reader could still cite the source. The manager stopped the service and released the writer lock. The test compared all 91 installed Python sources with release wheel SHA-256 `f402a1d7384019d1bb88e334e622284cc5be94bbf62ca38c385ede4f447589fd`. It loaded a uniquely named runtime-only copy of the published unit with private synthetic profile paths. The published executable path worked directly. All 12 assertions passed. [Final service run](linux-systemd-final.json) · [Previous candidate](linux-systemd.json) · [Driver](systemd_journey.py)

To repeat the service test, run these commands as the service user in a systemd Linux session. Point `BUNDLE` at the extracted release, and run from the source checkout containing the drivers. The receipt path must be new.

```sh
tool="$(uv tool dir)/northstar-agent-memory/bin/python"
cli="$(uv tool dir --bin)/northstar"
env -u PYTHONPATH "$tool" experiments/desktop-delivery/systemd_journey.py \
  "$cli" "$BUNDLE/deploy/systemd/northstar-worker.service" \
  "$BUNDLE"/northstar_agent_memory-*-py3-none-any.whl "$PWD/systemd-receipt.json"
```

### Automatic start across a WSL guest restart

The acceptance guest had a preexisting systemd linger policy for non-root UID 1000. The operator enabled a uniquely named copy of the same shipping unit, with a new owner-only encrypted profile, and observed it inactive with PID 0. One raw synthetic turn was waiting and there were no maintained records.

The operator terminated only the dedicated WSL distribution. The first process requested on the new boot was a root-only observation. It reported PID 1 as systemd, `systemctl is-active user@1000.service` returned `active`, and `systemctl --user --machine=northstar@.host is-active northstar-boot-kxnlhdbm.service` returned `active`. The account's process list contained the Northstar worker before a command was run as that account. No one issued an explicit start request on the new boot. The subsequent unprivileged verifier found the pending event already maintained and retrieved the same private synthetic marker with the original message ID. It stopped and disabled the test unit and removed its files, test profile and separate key. All 13 automatic checks passed. The WSL VM kernel boot ID was unchanged and the distro's PID 1 start time changed, so this demonstrates a distribution restart. [Guest restart receipt](linux-systemd-boot-final.json) · [Two-phase driver](systemd_boot.py)

To repeat on a disposable WSL guest, run `systemd_boot.py prepare "$BUNDLE"` with the installed tool's Python and retain the printed private profile path and unit name. Terminate that guest only, then boot it as root and inspect both `user@UID.service` and the user's unit. As the service account run `systemd_boot.py finish "$PROFILE" "$NEW_RECEIPT_PATH"` with the same Python. The preparation step only enables the service. The finish step reads, checks and cleans up its own synthetic state.

Codex CLI 0.177.0-alpha.2.1 on Windows accepted the account's saved ChatGPT session. The same installed program rejected an isolated empty login and a synthetic file-based API credential before any prompt was submitted. The test exercised the isolated project route's credential-store selection. It saved only the verdicts and CLI version. All 290 harness and CLI tests passed separately on Windows and on the Linux guest. These include simulated file, keyring and automatic store selection and simulated Claude OAuth routes. [Windows CLI receipt](windows-provider-isolated-store.json) · [Driver](provider_preflight.py) · [OpenAI credential stores](https://learn.chatgpt.com/docs/auth) · [Anthropic login methods](https://code.claude.com/docs/en/authentication)

```sh
uv run --locked --python 3.14 pytest -q tests/models/test_model_harness_codex.py \
  tests/models/test_model_harness_claude.py tests/test_cli.py
```

The Linux service runs used local maintenance and made zero external model calls. A separately signed-in native Linux Codex or Claude account, a remotely hosted private cloud deployment, and a physical Linux machine's cold boot still require their own runs. The Linux integration used WSL2 with a kernel and systemd user manager in the dedicated guest.
