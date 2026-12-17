1  TRUE  11 tests, OK.
2  FALSE parse_ts strips only "Z" and uses a format without %z; "+02:00" raises ValueError, so the line is
         counted as malformed. No conversion exists.
3  TRUE  parse_since handles \d+[smhd]; test_since_relative covers 2h and 30m.
4  FALSE the flag is only hidden (help=argparse.SUPPRESS); `--legacy-format` is still accepted, exit 0.
5  TRUE  README lists `--top N`.
6  FALSE the CLI prints error=36. grep -c ERROR gives 37 because one WARN line says "retrying after ERROR from billing".
7  TRUE  `if not line.strip(): continue`.
8  FALSE Counter.most_common keeps first-seen order for ties: on the sample "payment failed..." (12) comes
         before "db timeout..." (12), and "upstream 502..." (6) before "cache miss storm" (6).
9  TRUE  parse_line returns None, counted as malformed, loop continues.
10 TRUE  same dict; test_json_matches_text.
11 FALSE str.removesuffix (parse.py parse_ts) is Python 3.9+; on 3.8 every parse raises AttributeError.
12 TRUE  level.upper(); test_level_case_insensitive.
