# Protect and recover a Linux profile

For a new single-user Linux installation, enroll the vault before registering a project.

```sh
northstar capture enroll --vault --create-key
northstar desk init /absolute/path/to/project --model local
northstar doctor
```

The first command creates a random 32-byte key under `$XDG_CONFIG_HOME/northstar/vault.key` (normally `~/.config/northstar/vault.key`) in mode `0400`. It creates parent directories as needed and refuses to overwrite an existing key. Keep an independent secure recovery copy. For a new profile that should reuse an existing key, use `northstar capture enroll --vault`. Rerunning enrollment on a completed vault verifies it. An interrupted database conversion can resume under the same key. Enrollment accepts an empty profile or a freshly registered profile containing only recognized registration metadata.

For a Linux service, provision 32 random binary bytes through its secret manager and mount them read-only as a regular file, outside the data root, archives and Git. The service account must be able to read this single-link, mode-`0400` file. The owner must be the service user or root. Each path component must be free of symlinks and untrusted write access. Configure one of the following and give the CLI, worker and authorized MCP child the same key source.

| Setting | Which file Northstar opens |
| --- | --- |
| `NORTHSTAR_VAULT_KEY_FILE=/absolute/mounted/path` | That file, opened read-only. The variable contains the path only. |
| systemd `LoadCredential=northstar-vault.key:…` | `$CREDENTIALS_DIRECTORY/northstar-vault.key`, when the explicit variable is absent and ownership and mode pass verification. |
| Local default | The XDG config file above, when neither service setting is present. |

```sh
export NORTHSTAR_VAULT_KEY_FILE=/run/secrets/northstar-vault-key
northstar capture enroll --vault
northstar desk init /srv/my-project --model local
northstar desk backup /separate/archive/northstar-01
northstar desk verify /separate/archive/northstar-01
```

For recovery, make the original recovery key available to the restoring Linux user. The mount path can change. The restore destination must be new. For example, with `NORTHSTAR_HOME=/srv/recovered-northstar`, use `northstar desk restore /separate/archive/northstar-01 /srv/recovered-northstar/data`. The original project directory stored at registration must also be available for operations that require it. A missing or different key, an altered envelope or a changed archive fails verification. Keep the mounted key out of the same backup. Losing every copy prevents recovery.

SQLCipher encrypts the databases with a random per-profile key. The profile marker contains that key wrapped by AES-256-GCM. Binary snapshots and protected archive blocks use AES-256-GCM under a separate HKDF-derived key. The manifest is authenticated. Names, sizes, database presence and content-addressed filenames remain observable. The vault protects the files it writes. A user or privileged process with access to the account and recovery key can decrypt them. A local key on the same filesystem offers limited protection against theft of the whole filesystem. For that threat, keep the key in an independent secret service or use host volume encryption. OS swap, host-provider accounts, manually exported files and preexisting copies have their own storage controls.

An existing deployment may use a directly mounted active LUKS1/2 filesystem instead. Northstar compares the actual device with its sysfs and `/dev/mapper` entries, checks suspension and queries `cryptsetup status` for an accepted cipher and key size. Unknown filesystems, stacked devices it cannot trace and unverifiable volume status fail closed. A SQLCipher vault can run on an ordinary filesystem. Legacy plaintext capture spooling is disabled for vault profiles. Legacy evaluation files require a separate verified LUKS destination. An explicit synthetic test run uses `NORTHSTAR_TEST_MODE=1` and a resolved temporary path below `/tmp` or `/var/tmp`.

## Verification, 2026-12-11

| Environment | Command and observed result |
| --- | --- |
| Ubuntu 24.04 on WSL2 x86-64, Linux 5.15.146.1, glibc 2.39, regular uid 1000, Python 3.14.7, SQLCipher 4.20.0, cryptography 51.0.1 | `python -m pytest -q tests/core/test_linux_vault.py` returned **15 passed in 9.39 s**. The production-mode CLI refused unprotected first use, created a mode-0400 key, registered a project, maintained a synthetic decision and recovered the original text and source ID through a fresh CLI after erasing the source profile and remounting the recovery key. The suite inspected real ciphertext, SQLite headers, backup contents, tamper refusal, two interrupted-enrollment boundaries, kernel locking, symlinks, hard links, FIFO, incorrect file modes and missing/wrong secrets. |
| Same guest, disposable LUKS2-backed ext4 filesystem | `python -I experiments/desktop-delivery/linux_luks_probe.py` created a 64 MiB file, verified the mapper and backing inode before formatting, mounted it, and reopened a real project registration as root. The adjacent ordinary directory was refused. The ordinary uid 1000 process could not verify the mapper and correctly abstained. The volume was unmounted and closed. |
| Windows native regression | `python -m pytest -q tests/core/test_vault.py tests/core/test_db.py tests/connectors/test_restart_and_vault.py` returned **69 passed in 25.81 s** after the provider changes. Windows archives remain bound to the enrolling Windows account and machine. |

The regular-user WSL run exercised the production key-file provider. Read-only inspection of the LUKS mapper required guest root on this distribution, so regular users can use the vault without elevating Northstar. Native systemd credential delivery, production cloud tenancy and recovery between different physical Linux machines remain unverified. The separately mounted key moved within the tested Linux instance. [Linux storage receipt](../experiments/desktop-delivery/linux-storage.json) · [Disposable LUKS probe](../experiments/desktop-delivery/linux_luks_probe.py)

The inspected primary documentation describes the SQLCipher raw-key/export interfaces, AES-GCM nonce and authentication requirements, and service credential paths. Accessed 2026-12-11. The Linux x86-64 SQLCipher 0.6.5 wheel was published 2026-11-05. [SQLCipher API](https://www.zetetic.net/sqlcipher/sqlcipher-api/) · [SQLCipher Python release](https://pypi.org/project/sqlcipher3/0.6.5/) · [cryptography AES-GCM](https://cryptography.io/en/latest/hazmat/primitives/aead/) · [systemd.exec](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html) · [Linux dm-crypt](https://docs.kernel.org/admin-guide/device-mapper/dm-crypt.html) · [cryptsetup status](https://man7.org/linux/man-pages/man8/cryptsetup-status.8.html)
