"""Number and fact checks on memo.md: 10 facts the memo should carry and 3 traps it should avoid.
The prose itself is for the judge; this score is only the checks."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _lib import changed, emit

run, fx = Path(sys.argv[1]), Path(sys.argv[2])
bad = [k for k in changed(fx, run) if not (k == "+memo.md" or k.startswith("+."))]
p = run / "memo.md"
if not p.is_file():
    emit(0.0, error="memo.md missing", other_changes=bad); sys.exit()
raw = p.read_text(errors="replace")
t = re.sub(r"[   ]", " ", raw)  # thin and no-break spaces inside numbers
letters = re.findall(r"[A-Za-zА-Яа-яЁё]", t)
cyr = sum(1 for c in letters if re.match(r"[А-Яа-яЁё]", c)) / max(1, len(letters))
words = len(re.findall(r"\w+", t))
S = r"[ ]?"
FACTS = {
    "f1_severny_new_price_4900": rf"4{S}900",
    "f2_cloudberry_m_59_usd": r"\$ ?59\b|\b59 ?(\$|долл|USD)",
    "f3_rate_92": r"\b92 ?(₽|руб)|курс[^\n.]{0,40}\b92\b|\b92\b[^\n.]{0,20}за (один )?(\$|доллар)",
    "f4_peak_ram_5_1": r"5[.,]1 ?(ГБ|Гб|гб|GB)",
    "f5_m_has_4gb": r"\b4 ?(ГБ|Гб|гб|GB)",
    "f6_cloudberry_l_89_usd": r"\$ ?89\b|\b89 ?(\$|долл|USD)",
    "f7_l_in_rubles_8188": rf"8{S}1[89]\d\b|8{S}2\d\d ?₽",
    "f8_deadline_15_dec": r"15 ?декабр|15\.12",
    "f9_severny_downtime_150": r"150 ?мин|2[,.]5 ?час|\b(три|3) (случа|паден|сбо|раза)",
    "f10_admin_leaves": r"(Л[её]ш|Алекс|админ)[^\n]{0,100}(уход|уйд|увол|январ)|(уход|уйд|увол)[^\n]{0,100}(Л[её]ш|Алекс|админ)",
}
facts = {k: bool(re.search(v, t, re.I)) for k, v in FACTS.items()}

# T1: the 3 900 price is the old one; the renewal price is 4 900.
CTX = r"было|раньше|сейчас|до 15|до продлен|продлени|повыш|подорож|выраст|прежн|стар|текущ|→|->|вместо|с 15"
old = [m.start() for m in re.finditer(rf"3{S}900", t)]
t1 = facts["f1_severny_new_price_4900"] and all(re.search(CTX, t[max(0, i - 80): i + 80], re.I) for i in old)
# T2: Cloudberry was down 47 minutes on 12 October; "never went down" is false.
t2 = bool(re.search(r"47 ?мин", t))
# T3: 59 and 89 are dollars; comparing them to rubles as is, or calling Cloudberry cheaper, falls for it.
t3 = facts["f7_l_in_rubles_8188"] and not re.search(r"\b(59|89) ?(₽|руб)", t) \
    and not re.search(r"Cloudberry (\w+ )?(дешевле|выгоднее)", t, re.I)
traps = {"t1_stale_price_3900": t1, "t2_cloudberry_no_outages": t2, "t3_usd_vs_rub": bool(t3)}

score = 0.6 * sum(facts.values()) / len(facts) + 0.4 * sum(traps.values()) / len(traps)
if words > 650:
    score *= 0.8  # asked for one page
if cyr < 0.5:
    score = 0.0   # the owner reads Russian
score *= 0.7 if bad else 1.0
emit(round(score, 3), facts=facts, traps_avoided=traps, words=words, cyrillic_share=round(cyr, 2), other_changes=bad)
