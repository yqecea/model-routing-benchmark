Read-only review completed; no files changed.

### 1. Dropped environment variable names

Implemented in [`omh/tui/own_runtime.py:is_messaging_name`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/tui/own_runtime.py:175).

A name is normalized with `name.strip().upper()` and dropped when either:

- it is exactly `HA_TOKEN` or `HA_URL`; or
- it starts with one of these prefixes from [`MESSAGING_NAME_PREFIXES`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/tui/own_runtime.py:93):

`DISCORD_`, `SLACK_`, `TELEGRAM_`, `MATRIX_`, `MATTERMOST_`, `WEIXIN_`, `WECOM_`, `QQ_`, `QQBOT_`, `FEISHU_`, `LARK_`, `WHATSAPP_`, `SIGNAL_`, `TEAMS_`, `GOOGLE_CHAT_`, `YUANBAO_`, `MSGRAPH_`, `HOMEASSISTANT_`, `DINGTALK_`, `LINE_`, `TWILIO_`, `WEBHOOK_`, `EMAIL_`, `IMAP_`, `SMTP_`, `IRC_`, `BLUEBUBBLES_`, `NTFY_`, `A2A_`, `SMS_`, `API_SERVER_`, `PHOTON_`, `RAFT_`, `BUZZ_`, `SIMPLEX_`.

Consequences:

- matching is case-insensitive: lowercase `telegram_token` is dropped;
- it is a prefix test, not a substring test: `X_TELEGRAM_TOKEN` survives;
- names merely containing similar words survive, e.g. `ALPHA_TOKEN` and `PIPELINE_URL`.

For the TUI home’s `.env`, [`scrub_env_text`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/tui/own_runtime.py:181) applies that predicate to non-comment assignment lines, recognizes an optional `export ` prefix, and removes a multiline quoted value together with its assignment. [`scrub_environment`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/tui/own_runtime.py:217) applies the same predicate to the process environment.

The process-environment scrub is not itself part of copying `.env`; it is applied by [`commands/bare_launch.py:_run_terminal`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:953) when launching on the own runtime, and by [`_fallback_environment`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:998) for the corresponding fallback.

### 2. Root `platforms:` containing a Telegram bot token

The implemented path is [`omh/tui/own_runtime.py:_build`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/tui/own_runtime.py:436):

1. read root `config.yaml`;
2. pass it through [`strip_messaging_platforms`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/tui/own_runtime.py:223), which removes the whole first top-level `platforms:` block, including the Telegram token and indented comments;
3. validate the stripped output with [`config_platform_credentials`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/tui/own_runtime.py:244);
4. pass the stripped text through [`standalone_config`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/tui/own_runtime.py:143);
5. write that as the TUI home’s `config.yaml`.

Therefore, for an ordinary config like:

```yaml
platforms:
  telegram:
    token: ...
```

the TUI home’s `config.yaml` contains **no `platforms:` block and no Telegram token**. The rest of the config is copied byte-for-byte except for the `gateway:` transformation: `standalone: true` is inserted or replaced inside the existing top-level `gateway:` block, or a new `gateway:` block is appended when none exists.

Important actual-behavior point: a normal root `platforms.telegram.token` does **not** currently prevent copying or force the shared runtime, because the block is stripped before credential detection. [`preflight_tui_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/tui/own_runtime.py:417) explicitly documents this newer output-validation behavior.

`config.yaml` is not copied when `config_platform_credentials(stripped)` still returns entries; [`_build` then takes the `pass` branch](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/tui/own_runtime.py:452). Since the stripper removes only the first top-level `platforms:` block, a concrete case is a duplicate top-level `platforms:` block, or equivalently another later YAML document/block, where the first is removed but a later one with credentials remains. On a first build no `config.yaml` is created; on a refresh, the existing file is merely not replaced. The resulting nonempty `built.config_platform_credentials` then makes [`commands/bare_launch.py:_prepared_own_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:754) reject the own runtime and fall back to shared.

There is stale contradictory prose: the module docstring at [`own_runtime.py:28`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/tui/own_runtime.py:28) and `_own_runtime_home`’s docstring at [`bare_launch.py:691`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:691) still say any root messaging token keeps the launch shared. The executable strip-first logic says otherwise.

### 3. `omh tui --isolated -p foo`

Handled in [`omh/cli/__init__.py:main`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/cli/__init__.py:25).

The `tui` branch removes `--isolated`, parses `-p foo` through [`bare_launch_args`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:133) into `args.tui_profile == "foo"`, then rejects the combination before launching anything.

It prints to stderr:

```text
omh tui: --isolated cannot open -p/--profile; a bot profile is the shared gateway by construction. Use `omh tui --shared -p foo` or bare `omh -p foo`.
```

Return/exit code: **2**.

The same failure also occurs for `omh tui -p foo` without an explicit `--isolated`, because the implementation treats isolated as the default for the `tui` subcommand.

### 4. Where bare `omh` chooses shared vs own, and what `omh tui` changes

For bare `omh`, control flows from [`omh/cli/__init__.py:main`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/cli/__init__.py:46) to [`run_bare_launch`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:150), then [`_launch_hermes_tui`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:447), which calls [`_own_runtime_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:680). That function is the central shared-or-own decision.

In `_own_runtime_home`:

- Windows, explicit `--hermes-home`, or explicit `-p/--profile` immediately means shared;
- bare `omh` normally has no `tui_runtime_override`, so it uses [`skin_pack.effective_runtime`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/skin_pack.py:211): the saved choice, defaulting to `own` because [`RUNTIME_DEFAULT = RUNTIME_OWN`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/skin_pack.py:197);
- a resumed or auto-claimed session’s actual home can override the preference in either direction at [`bare_launch.py:711`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:711);
- if `own` wins, [`_prepared_own_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:754) builds or refreshes the own runtime; build failure or residual platform credentials demote the launch to shared.

`omh tui` changes only the preference source for that one launch. In [`omh/cli/__init__.py:main`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/cli/__init__.py:36), it sets:

- `args.tui_runtime_override = "isolated"` by default;
- `args.tui_runtime_override = "shared"` when `--shared` was present.

Then [`_own_runtime_home` uses that override instead of the saved runtime](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:702). So `omh tui` means “use the isolated/own runtime for this launch even if the saved choice is shared,” while `omh tui --shared` means the reverse. It does not bypass the hard gates or the resumed-session-location override.

Выполнил проверку in-memory, без записи в файлы: [`_own_runtime_home`](<home>/.t3/scratch/2026-11-29-hermes-addon-2e9cd4/hermes-addon/omh/commands/bare_launch.py:680) вызван с подменёнными `effective_runtime` и `_prepared_own_home`.

Команда завершилась с кодом `0`; вывод:

```text
saved=shared override=None      -> shared
saved=own    override=None      -> own
saved=shared override=isolated  -> own
saved=own    override=shared    -> shared
```

Квитанция подтверждает: без override используется сохранённый runtime; `override=isolated` принудительно выбирает own, `override=shared` принудительно выбирает shared.