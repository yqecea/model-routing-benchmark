Q1 env names dropped when the TUI builds its own runtime (tui/own_runtime.py: is_messaging_name /
   scrub_environment): any name that STARTS WITH one of MESSAGING_NAME_PREFIXES (DISCORD_, SLACK_,
   TELEGRAM_, MATRIX_, ... ~35 platform prefixes incl. API_SERVER_, WEBHOOK_, EMAIL_, SMTP_) compared
   upper-cased, or is exactly HA_TOKEN / HA_URL (MESSAGING_NAMES). Prefix, not substring:
   ALPHA_TOKEN / PIPELINE_URL stay. Applies to both the .env copy and the process environment.
Q2 config.yaml copy: the top-level `platforms:` block is stripped line by line (strip_messaging_platforms,
   not YAML-parsed) before copying; then config_platform_credentials re-checks the stripped text as
   OUTPUT validation; only if a credential key (token, api_key, bot_token, ... NOT `enabled`) is still
   found (i.e. the strip failed) the config is not copied at all. So a telegram token in platforms ends
   up absent from the TUI home config; the rest of the file is kept byte for byte (standalone_config).
Q3 `omh tui --isolated -p foo`: refused, prints "omh tui: --isolated cannot open -p/--profile; a bot
   profile is the shared gateway by construction ..." to stderr and returns exit code 2 (cli/__init__.py).
   Note: plain `omh tui -p foo` (no flag) is ALSO refused, since the default override is isolated.
Q4 without a flag (bare `omh`, not `omh tui`): commands/bare_launch.py decides
   own = effective_runtime(paths.omh_home) == RUNTIME_OWN (skin_pack.effective_runtime, values
   "shared"/"own"); `omh tui` sets args.tui_runtime_override which wins over it.
