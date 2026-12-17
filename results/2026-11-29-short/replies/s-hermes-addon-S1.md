Read-only research completed; no files changed.

1. **Dropped environment variable names**

   In `omh/tui/own_runtime.py`, the dropped names are:

   - Exact names: `HA_TOKEN`, `HA_URL`
   - Any name starting with one of:
     `DISCORD_`, `SLACK_`, `TELEGRAM_`, `MATRIX_`, `MATTERMOST_`, `WEIXIN_`, `WECOM_`, `QQ_`, `QQBOT_`, `FEISHU_`, `LARK_`, `WHATSAPP_`, `SIGNAL_`, `TEAMS_`, `GOOGLE_CHAT_`, `YUANBAO_`, `MSGRAPH_`, `HOMEASSISTANT_`, `DINGTALK_`, `LINE_`, `TWILIO_`, `WEBHOOK_`, `EMAIL_`, `IMAP_`, `SMTP_`, `IRC_`, `BLUEBUBBLES_`, `NTFY_`, `A2A_`, `SMS_`, `API_SERVER_`, `PHOTON_`, `RAFT_`, `BUZZ_`, `SIMPLEX_`

   Matching is done by `is_messaging_name`: strip surrounding whitespace, uppercase the name, then test exact membership in `MESSAGING_NAMES` or `startswith(MESSAGING_NAME_PREFIXES)`. It is therefore case-insensitive, prefix-based, and not substring-based. [own_runtime.py:89-99](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/tui/own_runtime.py) [own_runtime.py:175-178](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/tui/own_runtime.py)

   `scrub_env_text` applies that to the root `.env`; for `.env` lines it also removes a leading `export ` before testing the key, and drops a multi-line quoted value together with its key. `scrub_environment` applies the same predicate to the process environment. [own_runtime.py:181-220](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/tui/own_runtime.py)

   The process environment is only scrubbed when launching on the TUI’s own runtime home, in `commands/bare_launch.py::_run_terminal`. [bare_launch.py:953-959](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/commands/bare_launch.py)

2. **Root `config.yaml` with a Telegram token under `platforms:`**

   The Telegram token does **not** reach the TUI home. In fact, the whole top-level `platforms:` block is removed, not merely the token. This happens in `strip_messaging_platforms`: the first top-level line beginning exactly with `platforms:` is removed together with every indented line beneath it, including comments; a flow-style `platforms: {...}` line is removed whole. [own_runtime.py:223-241](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/tui/own_runtime.py)

   Then `_build` copies the remaining config with `gateway.standalone: true` inserted or replaced by `standalone_config`. So the TUI home’s `config.yaml` is effectively:

   ```yaml
   # root config, minus the entire top-level platforms: block
   gateway:
     standalone: true
     # existing gateway keys remain
   ```

   The write/copy logic is in `_build`. [own_runtime.py:444-463](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/tui/own_runtime.py)

   `config.yaml` is not copied at all when the post-strip validation still finds a platform credential: `_build` runs `config_platform_credentials(stripped)`, and if that returns non-empty it executes the `pass` branch instead of writing. The comments describe this as protection against a strip failure for a shape the line parser missed. In that case `built.config_platform_credentials` is non-empty and the launch stays on the shared gateway. Separately, if the root has no `config.yaml`, there is obviously nothing to copy.

   Important documentation mismatch: the module docstring still says a root config naming a messaging token is reported and the launch stays shared. That is stale for the normal case: the implementation now strips `platforms:` first, and `preflight_tui_home` explicitly says a root config with messaging adapters “no longer blocks the own runtime — only a strip failure would.” [own_runtime.py:417-433](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/tui/own_runtime.py) The stale wording is at `own_runtime.py` lines 28-30. [own_runtime.py:23-30](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/tui/own_runtime.py)

3. **`omh tui --isolated -p foo`**

   Exit code: **2**.

   In `omh/cli/__init__.py::main`, `-p foo` parses into `args.tui_profile`. Since the override is not `--shared`, the command is treated as isolated; isolated plus a bot profile is rejected before `run_bare_launch` is called:

   ```text
   omh tui: --isolated cannot open -p/--profile; a bot profile is the shared gateway by construction. Use `omh tui --shared -p foo` or bare `omh -p foo`.
   ```

   [__init__.py:25-45](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/cli/__init__.py)

   I verified the pure CLI path directly: `main(["tui", "--isolated", "-p", "foo"])` returned `2`.

4. **Where bare `omh` chooses shared vs own, and what `omh tui` changes**

   Bare `omh` is parsed in `omh/cli/__init__.py::main` and dispatched to `run_bare_launch`; `_launch_hermes_tui` then calls `_own_runtime_home(args, paths)`. [bare_launch.py:475-479](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/commands/bare_launch.py)

   The actual shared-or-own decision is in `commands/bare_launch.py::_own_runtime_home`:

   - Windows, explicit `--hermes-home`, or `-p/--profile` ⇒ shared (`None`)
   - if `args.tui_runtime_override` exists ⇒ `"isolated"` means own, anything else means shared
   - otherwise ⇒ `effective_runtime(paths.omh_home) == RUNTIME_OWN`

   [bare_launch.py:680-728](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/commands/bare_launch.py)

   `effective_runtime` is in `omh/skin_pack.py`: saved `own`/`shared` choice, otherwise the default `own`. [skin_pack.py:193-213](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/skin_pack.py)

   What `omh tui` changes: it always sets a per-launch `tui_runtime_override` before entering the same bare-launch path. Plain `omh tui` and `omh tui --isolated` force `"isolated"` for this launch; `omh tui --shared` forces `"shared"`. Therefore plain `omh tui` is **not identical** to bare `omh` when the user has saved `omh theme runtime shared`: bare `omh` honors that saved shared choice, while plain `omh tui` overrides it to isolated for that launch without saving the change. [__init__.py:21-40](file://<home>/.t3/scratch/2026-11-29-hermes-addon-a4a640/hermes-addon/omh/cli/__init__.py)

   One further nuance: `--resume`/auto-resume session-location logic inside `_own_runtime_home` can still redirect the launch to the home that actually contains the session.