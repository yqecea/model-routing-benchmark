### 1. Dropped environment variable names and matching

- **Files & functions**: [`is_messaging_name`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:175), [`scrub_env_text`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:181), [`scrub_environment`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:217), and [`_build`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:436) (called by [`build_tui_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:382)); also applied to the child process env at launch in [`_run_terminal`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:956) and [`_fallback_environment`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:998).
- **Names dropped**:
  - **Exact names** in `MESSAGING_NAMES` ([`own_runtime.py:99`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:99)): `HA_TOKEN`, `HA_URL`.
  - **Prefixes** in `MESSAGING_NAME_PREFIXES` ([`own_runtime.py:93-98`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:93)):
    `DISCORD_`, `SLACK_`, `TELEGRAM_`, `MATRIX_`, `MATTERMOST_`, `WEIXIN_`, `WECOM_`, `QQ_`, `QQBOT_`, `FEISHU_`, `LARK_`, `WHATSAPP_`, `SIGNAL_`, `TEAMS_`, `GOOGLE_CHAT_`, `YUANBAO_`, `MSGRAPH_`, `HOMEASSISTANT_`, `DINGTALK_`, `LINE_`, `TWILIO_`, `WEBHOOK_`, `EMAIL_`, `IMAP_`, `SMTP_`, `IRC_`, `BLUEBUBBLES_`, `NTFY_`, `A2A_`, `SMS_`, `API_SERVER_`, `PHOTON_`, `RAFT_`, `BUZZ_`, `SIMPLEX_`.
- **How a name is matched**:
  - `is_messaging_name(name)` normalizes with `upper = name.strip().upper()` and returns `upper in MESSAGING_NAMES or upper.startswith(MESSAGING_NAME_PREFIXES)` (case-insensitive exact match or prefix match, not substring).
  - When scrubbing `.env` ([`scrub_env_text`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:181)), non-comment lines with `=` have the LHS extracted via `partition("=")`, `removeprefix("export ").strip()` applied, and are tested with `is_messaging_name(name)` (multi-line single/double-quoted values are also dropped completely via `_unescaped`).
  - When scrubbing a process env dict ([`scrub_environment`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:217)), every key in `environ` is tested directly with `is_messaging_name(name)`.

---

### 2. Root `config.yaml` with `platforms:` (Telegram bot token) and when `config.yaml` is not copied

- **What ends up in the TUI home's `config.yaml`**:
  - In [`_build`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:445), `root / "config.yaml"` is passed through [`strip_messaging_platforms`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:223), which removes the entire top-level `platforms:` block (from the line starting with `platforms:` up to the next non-blank, non-comment top-level line), leaving the rest of the file byte-for-byte intact. No `platforms:` section or Telegram token remains.
  - The stripped text is then passed through [`standalone_config`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:143), which ensures `standalone: true` is set inside the top-level `gateway:` block (replacing an existing `standalone:` child, inserting it as the first child of `gateway:`, rewriting an inline `gateway: ...`, or appending `gateway:\n  standalone: true\n`), and written to `home / "config.yaml"`.
- **When `config.yaml` is not copied at all**:
  - When `root / "config.yaml"` does not exist (`not source.is_file()` in [`_build`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:446)) or is invalid UTF-8 ([`_decode`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:601) raises `ValueError`).
  - When [`config_platform_credentials`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:244) still finds credentials in the output of `strip_messaging_platforms(text)` ([`_build`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:452) and [`preflight_tui_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:432))—i.e., if the line-based stripper failed to remove all `platforms.<name>.<key>` entries (`PLATFORM_CREDENTIAL_KEYS` or non-empty inline values). In that case, [`_build`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:456) takes the `if platform_credentials: pass` branch so `config.yaml` is not copied at all, records `config_platform_credentials` in `TuiHome` / `omh-tui-home.json`, and [`_prepared_own_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:770) falls back to the shared gateway.
  - (If `home / "config.yaml"` already exists with matching `mtime_ns` and identical bytes, [`_build`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/tui/own_runtime.py:458) skips rewriting it as an idempotent no-op.)

---

### 3. Running `omh tui --isolated -p foo`

- **File & function**: [`main`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/cli/__init__.py:17) (with [`bare_launch_args`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:133)).
- **Behavior**:
  - `main` sees `raw_argv[0] == "tui"`, removes `--isolated` (`override = "isolated"`), and parses the remaining `["-p", "foo"]` via `bare_launch_args`, which sets `args.tui_profile = "foo"`.
  - It sets `args.tui_runtime_override = "isolated"`, detects `getattr(args, "tui_profile", None)` is truthy, prints an error to `sys.stderr`:
    `omh tui: --isolated cannot open -p/--profile; a bot profile is the shared gateway by construction. Use \`omh tui --shared -p foo\` or bare \`omh -p foo\`.`
  - Nothing is built or launched.
- **Exit code**: **`2`** ([`__init__.py:44`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/cli/__init__.py:44)).

---

### 4. Shared-or-own runtime decision for bare `omh` vs. `omh tui`

- **Where bare `omh` makes the decision**:
  - [`main`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/cli/__init__.py:46) -> [`run_bare_launch`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:150) -> [`_launch_hermes_tui`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:447) -> **[`_own_runtime_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:680)** (with auto-resume pre-checking via [`_own_claim_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:549) and [`_own_home_allowed`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:563) inside [`_claim_dropped_session`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:610)).
  - Inside `_own_runtime_home`:
    1. Immediately returns `None` (shared gateway) on Windows (`os.name == "nt"`), `--hermes-home`, or `-p`/`--profile`.
    2. Since `args.tui_runtime_override` is `None` for bare `omh`, it calls [`effective_runtime`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/skin_pack.py:211) (which calls [`read_runtime_choice`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/skin_pack.py:205) and falls back to `RUNTIME_DEFAULT = RUNTIME_OWN = "own"`).
    3. If resuming/reopening a session that exists in only one store, it flips to the store that owns that session ([`bare_launch.py:719-726`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:719)).
    4. If `own` is `True`, [`_prepared_own_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:754) builds/refreshes the own home (falling back to shared on error or residual `config_platform_credentials`).
- **What `omh tui` changes about it**:
  - In [`main`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/cli/__init__.py:25), `omh tui` sets `args.tui_runtime_override` for that single launch:
    - `omh tui` (default) or `omh tui --isolated` sets `args.tui_runtime_override = "isolated"` (and rejects `-p`/`--profile` with exit code `2`).
    - `omh tui --shared` sets `args.tui_runtime_override = "shared"`.
  - In [`_own_runtime_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-55cb79/hermes-addon/omh/commands/bare_launch.py:702), when `tui_runtime_override` is not `None`, `own` is set to `override == "isolated"`, **bypassing `effective_runtime(paths.omh_home)`** (the saved `omh theme runtime` choice) for that launch without persisting any change. (Session-location overrides, Windows/`--hermes-home` guards, and build-failure fallbacks in `_own_runtime_home` still apply.)