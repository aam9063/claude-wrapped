#!/usr/bin/env python3
"""
Claude Wrapped: compute yearly stats from local Claude Code session logs.

Claude Code stores every session as a JSONL file under ~/.claude/projects/<project>/<session>.jsonl
(or $CLAUDE_CONFIG_DIR/projects). This script reads them all, keeps the records from the requested
year and prints a stats JSON. Nothing leaves the machine.

Usage:
  python3 claude_code_stats.py --year 2026 --out stats.json
  python3 claude_code_stats.py --year 2026 --out stats.json --draft-slides wrapped.json --lang es
  python3 claude_code_stats.py --no-text ...   # never include any prompt text in the output
"""
import argparse
import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python < 3.9
    ZoneInfo = None

SESSION_GAP = timedelta(minutes=30)  # gaps longer than this count as idle time

STOPWORDS = set("""
the a an and or but if then else for with from into onto this that these those there here what which who whom whose
when where why how all any both each few more most other some such no nor not only own same so than too very can will
just should now is are was were be been being have has had having do does did doing it its i me my we our you your he
she they them their his her about above below over under again further once also make use using get want need like
please thanks thank file files code line lines let lets add new one two way sure ok okay yes yeah
el la los las un una unos unas y o pero si sino que de del al en con por para como cuando donde porque este esta estos
estas ese esa esos esas eso esto lo le les se su sus mi mis tu tus nos es son era fue ser estar está están hay tengo
tiene hacer hace haz quiero puedes puede más menos muy ya no sí también todo toda todos todas otro otra algo nada cada
gracias favor ahora bien vale porfa entonces hola mira pues
""".split())

POLITE_RE = re.compile(r"\b(please|pls|thanks|thank you|thx|por favor|porfa|gracias)\b", re.I)
COMMAND_RE = re.compile(r"<command-name>\s*/?([^<\s]+)\s*</command-name>")
WORD_RE = re.compile(r"[a-záéíóúñü][a-záéíóúñü0-9_\-]{3,}", re.I)


def default_roots():
    roots = []
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        roots.append(os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "projects"))
    home = os.path.expanduser("~")
    roots += [os.path.join(home, ".claude", "projects"), os.path.join(home, ".config", "claude", "projects")]
    seen, out = set(), []
    for r in roots:
        r = os.path.realpath(r)
        if r not in seen and os.path.isdir(r):
            seen.add(r)
            out.append(r)
    return out


def parse_ts(value, tz):
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(tz) if tz else dt.astimezone()


def text_of(content):
    """Return (plain_text, only_tool_results) for a user message content."""
    if isinstance(content, str):
        return content, False
    if isinstance(content, list):
        texts, kinds = [], set()
        for block in content:
            if isinstance(block, dict):
                kinds.add(block.get("type"))
                if block.get("type") == "text":
                    texts.append(block.get("text", ""))
        return "\n".join(texts), (kinds == {"tool_result"})
    return "", False


def project_name(rec, path):
    cwd = rec.get("cwd")
    if cwd:
        return os.path.basename(cwd.rstrip("/\\")) or cwd
    # fallback: folder name is the cwd with separators replaced by "-"
    folder = os.path.basename(os.path.dirname(path))
    return folder.strip("-").split("-")[-1] or folder


def pretty_tool(name):
    """mcp__supabase__execute_sql -> supabase · execute_sql"""
    if name.startswith("mcp__"):
        parts = name.split("__", 2)
        return " · ".join(p for p in parts[1:] if p)
    return name


def streak(dates):
    best = cur = 0
    best_end = None
    prev = None
    for d in sorted(dates):
        cur = cur + 1 if prev and (d - prev).days == 1 else 1
        if cur > best:
            best, best_end = cur, d
        prev = d
    if not best_end:
        return {"days": 0}
    start = best_end - timedelta(days=best - 1)
    return {"days": best, "from": start.isoformat(), "to": best_end.isoformat()}


def top(counter, n=5):
    return [{"label": k, "value": v} for k, v in counter.most_common(n)]


def compute(year, roots, tz, include_text):
    files = []
    for r in roots:
        files += glob.glob(os.path.join(r, "**", "*.jsonl"), recursive=True)

    seen_uuids, seen_msg_ids = set(), set()
    tokens = Counter()
    models, tools, mcp_servers, bash_cmds, exts, slash = Counter(), Counter(), Counter(), Counter(), Counter(), Counter()
    projects_prompts, projects_sessions = Counter(), defaultdict(set)
    words = Counter()
    months, weekdays, hours = Counter(), Counter(), Counter()
    day_prompts = Counter()
    sessions = defaultdict(lambda: {"times": [], "prompts": 0, "project": None})
    versions = []
    branches = set()
    prompt_lengths = []
    polite = 0
    sidechain_msgs = 0
    first_prompt = None
    longest_prompt = None
    assistant_msgs = 0

    for path in files:
        try:
            fh = open(path, "r", encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(rec, dict):
                    continue
                uid = rec.get("uuid")
                if uid:
                    if uid in seen_uuids:  # resumed/forked sessions repeat history
                        continue
                    seen_uuids.add(uid)
                ts = parse_ts(rec.get("timestamp"), tz)
                if not ts or ts.year != year:
                    continue
                rtype = rec.get("type")
                if rtype not in ("user", "assistant"):
                    continue

                sid = rec.get("sessionId") or os.path.splitext(os.path.basename(path))[0]
                proj = project_name(rec, path)
                s = sessions[sid]
                s["times"].append(ts)
                s["project"] = s["project"] or proj
                projects_sessions[proj].add(sid)
                if rec.get("version"):
                    versions.append((ts, rec["version"]))
                if rec.get("gitBranch") and rec["gitBranch"] not in ("HEAD", ""):
                    branches.add((proj, rec["gitBranch"]))
                if rec.get("isSidechain"):
                    sidechain_msgs += 1

                msg = rec.get("message") or {}

                if rtype == "user":
                    if rec.get("isMeta") or rec.get("isSidechain"):
                        continue
                    text, only_results = text_of(msg.get("content"))
                    if only_results or not text.strip():
                        continue
                    m = COMMAND_RE.search(text)
                    if m:
                        slash["/" + m.group(1)] += 1
                        continue
                    if text.lstrip().startswith(("<local-command", "<command-", "Caveat:", "[Request interrupted")):
                        continue
                    # a real prompt typed by the human
                    s["prompts"] += 1
                    projects_prompts[proj] += 1
                    months[ts.month] += 1
                    weekdays[ts.weekday()] += 1
                    hours[ts.hour] += 1
                    day_prompts[ts.date()] += 1
                    prompt_lengths.append(len(text))
                    polite += len(POLITE_RE.findall(text))
                    for w in WORD_RE.findall(text.lower()):
                        if w not in STOPWORDS and not w.isdigit():
                            words[w] += 1
                    if first_prompt is None or ts < first_prompt[0]:
                        first_prompt = (ts, text.strip())
                    if longest_prompt is None or len(text) > longest_prompt[1]:
                        longest_prompt = (ts, len(text))

                elif rtype == "assistant":
                    mid = msg.get("id") or uid
                    model = msg.get("model")
                    first_time = mid not in seen_msg_ids
                    if first_time:
                        seen_msg_ids.add(mid)
                        assistant_msgs += 1
                        if model and not model.startswith("<"):
                            models[model] += 1
                        usage = msg.get("usage") or {}
                        for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
                            v = usage.get(k)
                            if isinstance(v, (int, float)):
                                tokens[k] += int(v)
                    for block in msg.get("content") or []:
                        if not isinstance(block, dict) or block.get("type") != "tool_use":
                            continue
                        name = block.get("name") or "?"
                        if name.startswith("mcp__"):
                            parts = name.split("__")
                            mcp_servers[parts[1] if len(parts) > 1 else name] += 1
                        tools[pretty_tool(name)] += 1
                        inp = block.get("input") or {}
                        if name in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
                            fp = inp.get("file_path") or inp.get("notebook_path") or ""
                            ext = os.path.splitext(fp)[1].lower()
                            if ext:
                                exts[ext] += 1
                        if name == "Bash":
                            cmd = (inp.get("command") or "").strip().split()
                            if cmd:
                                first = cmd[0]
                                if first in ("sudo", "npx", "uvx", "bunx", "pnpm", "yarn") and len(cmd) > 1:
                                    first = f"{first} {cmd[1]}"
                                bash_cmds[os.path.basename(first)] += 1

    # sessions: active time = sum of gaps shorter than SESSION_GAP
    sess_list = []
    total_active = timedelta()
    for sid, s in sessions.items():
        t = sorted(s["times"])
        active = timedelta()
        for a, b in zip(t, t[1:]):
            if b - a <= SESSION_GAP:
                active += b - a
        total_active += active
        sess_list.append({"id": sid, "project": s["project"], "start": t[0], "active": active, "prompts": s["prompts"]})
    sess_list = [s for s in sess_list if s["prompts"] > 0]

    active_days = set(day_prompts)
    total_prompts = sum(day_prompts.values())
    week_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    longest = max(sess_list, key=lambda s: s["active"], default=None)
    busiest_day = max(day_prompts.items(), key=lambda kv: kv[1], default=None)
    night = sum(v for h, v in hours.items() if h < 6)
    early = sum(v for h, v in hours.items() if 6 <= h < 9)
    weekend = weekdays[5] + weekdays[6]

    versions.sort()
    out = {
        "source": "claude-code",
        "year": year,
        "log_roots": roots,
        "files_scanned": len(files),
        "totals": {
            "sessions": len(sess_list),
            "prompts": total_prompts,
            "assistant_messages": assistant_msgs,
            "active_days": len(active_days),
            "active_hours": round(total_active.total_seconds() / 3600, 1),
            "projects": len([p for p in projects_prompts if projects_prompts[p] > 0]),
            "git_branches": len(branches),
            "subagent_messages": sidechain_msgs,
            "slash_commands": sum(slash.values()),
            "tool_calls": sum(tools.values()),
            "files_edited_ops": sum(exts.values()),
            "polite_words": polite,
        },
        "tokens": {
            "input": tokens["input_tokens"],
            "output": tokens["output_tokens"],
            "cache_write": tokens["cache_creation_input_tokens"],
            "cache_read": tokens["cache_read_input_tokens"],
            "total": sum(tokens.values()),
        },
        "top_projects": [
            {"label": p, "value": c, "sessions": len(projects_sessions[p])} for p, c in projects_prompts.most_common(5)
        ],
        "top_tools": top(tools, 8),
        "top_mcp_servers": top(mcp_servers, 5),
        "top_bash_commands": top(bash_cmds, 8),
        "top_file_types": top(exts, 8),
        "top_slash_commands": top(slash, 5),
        "top_models": top(models, 5),
        "top_words": top(words, 15),
        "by_month": [{"label": month_names[m - 1], "value": months.get(m, 0)} for m in range(1, 13)],
        "by_weekday": [{"label": week_names[d], "value": weekdays.get(d, 0)} for d in range(7)],
        "by_hour": [hours.get(h, 0) for h in range(24)],
        "highlights": {
            "busiest_month": month_names[max(months, key=months.get) - 1] if months else None,
            "busiest_weekday": week_names[max(weekdays, key=weekdays.get)] if weekdays else None,
            "peak_hour": max(hours, key=hours.get) if hours else None,
            "busiest_day": {"date": busiest_day[0].isoformat(), "prompts": busiest_day[1]} if busiest_day else None,
            "longest_streak": streak(active_days),
            "longest_session": {
                "project": longest["project"],
                "date": longest["start"].date().isoformat(),
                "active_hours": round(longest["active"].total_seconds() / 3600, 1),
                "prompts": longest["prompts"],
            } if longest else None,
            "night_owl_share": round(night / total_prompts, 3) if total_prompts else 0,
            "early_bird_share": round(early / total_prompts, 3) if total_prompts else 0,
            "weekend_share": round(weekend / total_prompts, 3) if total_prompts else 0,
            "avg_prompt_chars": round(sum(prompt_lengths) / len(prompt_lengths)) if prompt_lengths else 0,
            "longest_prompt_chars": longest_prompt[1] if longest_prompt else 0,
            "first_session_date": min(active_days).isoformat() if active_days else None,
            "first_version": versions[0][1] if versions else None,
            "last_version": versions[-1][1] if versions else None,
        },
    }
    if include_text and first_prompt:
        out["highlights"]["first_prompt_of_year"] = {
            "date": first_prompt[0].date().isoformat(),
            "text": first_prompt[1][:160] + ("…" if len(first_prompt[1]) > 160 else ""),
        }
    return out


def fmt(n):
    if n >= 1_000_000_000:
        return f"{n / 1e9:.1f}B"
    if n >= 1_000_000:
        return f"{n / 1e6:.1f}M"
    if n >= 10_000:
        return f"{n / 1e3:.0f}K"
    return n


def draft_slides(st, lang):
    """A sensible default deck. Claude is expected to rewrite captions, fill the TODOs and add story slides."""
    es = lang.startswith("es")
    T = (lambda e, s: s) if es else (lambda e, s: e)
    es_months = dict(zip(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
                         ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]))
    M = (lambda m: es_months.get(m, m)) if es else (lambda m: m)
    by_month = [{"label": M(i["label"]), "value": i["value"]} for i in st["by_month"]]
    t, h, tk = st["totals"], st["highlights"], st["tokens"]
    projects = [{"label": p["label"], "sub": T(f"{p['value']} prompts · {p['sessions']} sessions",
                                               f"{p['value']} prompts · {p['sessions']} sesiones")} for p in st["top_projects"]]
    slides = [
        {"kind": "intro", "title": f"Claude Wrapped *{st['year']}*",
         "subtitle": T("Your year coding with Claude Code", "Tu año programando con Claude Code")},
        {"kind": "statement", "text": T(f"*{t['prompts']:,} prompts* kept you company this year",
                                        f"*{t['prompts']:,} prompts* te hicieron compañía este año".replace(",", ".")),
         "caption": T("But one project rose above them all. Cue the countdown.",
                      "Pero un proyecto destacó sobre todos. Empieza la cuenta atrás.")},
    ]
    if projects:
        slides.append({"kind": "list", "title": T("Your top projects", "Tus proyectos top"), "items": projects})
    slides += [
        {"kind": "stat", "label": T("Sessions", "Sesiones"), "value": t["sessions"],
         "caption": T(f"across {t['projects']} projects and *{t['active_days']} days*",
                      f"en {t['projects']} proyectos y *{t['active_days']} días*")},
        {"kind": "stat", "label": T("Tokens moved", "Tokens movidos"), "value": fmt(tk["total"]),
         "caption": T(f"*{fmt(tk['output'])}* of them written by Claude", f"*{fmt(tk['output'])}* escritos por Claude")},
    ]
    if st["top_tools"]:
        slides.append({"kind": "bars", "title": T("Claude's favourite tools", "Las herramientas favoritas de Claude"),
                       "items": st["top_tools"][:6]})
    if st["top_words"]:
        slides.append({"kind": "mosaic", "title": T("Out of everything you typed, one word stood out",
                                                     "De todo lo que escribiste, una palabra destacó"),
                       "items": [w["label"] for w in st["top_words"]], "highlight": 0,
                       "caption": T(f"You wrote it {st['top_words'][0]['value']} times",
                                    f"La escribiste {st['top_words'][0]['value']} veces")})
    if st["top_file_types"]:
        slides.append({"kind": "list", "title": T("What you edited most", "Lo que más editaste"),
                       "items": [{"label": e["label"], "sub": T(f"{e['value']} edits", f"{e['value']} ediciones")}
                                 for e in st["top_file_types"][:5]]})
    slides.append({"kind": "months", "title": T("Your year, month by month", "Tu año, mes a mes"), "items": by_month,
                   "caption": T(f"*{h['busiest_month']}* was your peak", f"*{M(h['busiest_month'])}* fue tu mes más intenso")})
    slides.append({"kind": "hours", "title": T("When you code", "Cuándo programas"), "values": st["by_hour"],
                   "caption": T(f"Peak hour: *{h['peak_hour']}:00*", f"Hora punta: *{h['peak_hour']}:00*")})
    if h["longest_streak"].get("days"):
        slides.append({"kind": "stat", "label": T("Longest streak", "Racha más larga"), "value": h["longest_streak"]["days"],
                       "caption": T("days in a row with Claude", "días seguidos con Claude")})
    if h["longest_session"]:
        ls = h["longest_session"]
        slides.append({"kind": "stat", "label": T("Longest session", "Sesión más larga"), "value": f"{ls['active_hours']}h",
                       "caption": f"{ls['project']} · {ls['date']}"})
    slides.append({"kind": "archetype", "title": T("Your coder archetype", "Tu arquetipo"),
                   "name": "TODO", "emoji": "✨", "description": "TODO: write this from the stats"})
    slides.append({"kind": "summary", "title": f"Claude Wrapped {st['year']}", "emoji": "✨", "cover_label": "TODO archetype name",
                   "columns": [
                       {"title": T("Top projects", "Top proyectos"), "items": [p["label"] for p in st["top_projects"]]},
                       {"title": T("Top tools", "Top herramientas"), "items": [x["label"] for x in st["top_tools"][:5]]},
                   ],
                   "stats": [{"label": T("Prompts", "Prompts"), "value": t["prompts"]},
                             {"label": "Tokens", "value": fmt(tk["total"])}],
                   "footer": f"Claude Wrapped {st['year']}"})
    return {"year": st["year"], "lang": lang, "name": "", "palette": "holo", "slides": slides}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, default=datetime.now().year)
    ap.add_argument("--root", action="append", help="Log folder(s) to scan. Defaults to ~/.claude/projects")
    ap.add_argument("--tz", help="IANA timezone for hours/days, e.g. Europe/Madrid. Defaults to system local.")
    ap.add_argument("--out", default="stats.json")
    ap.add_argument("--draft-slides", help="Also write a draft wrapped.json deck to this path")
    ap.add_argument("--lang", default="en", help="Language for the draft deck (en, es)")
    ap.add_argument("--no-text", action="store_true", help="Never include any prompt text in the output")
    a = ap.parse_args()

    tz = ZoneInfo(a.tz) if (a.tz and ZoneInfo) else None
    roots = [os.path.expanduser(r) for r in a.root] if a.root else default_roots()
    if not roots:
        sys.exit("No Claude Code logs found (looked in ~/.claude/projects). Pass --root <folder>.")

    st = compute(a.year, roots, tz, include_text=not a.no_text)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)
    print(f"Scanned {st['files_scanned']} files · {st['totals']['sessions']} sessions · "
          f"{st['totals']['prompts']} prompts in {a.year} → {a.out}")
    if st["totals"]["prompts"] == 0:
        print(f"Warning: no prompts found for {a.year}. Check --year or --root.", file=sys.stderr)
    elif st["totals"]["sessions"] < 5 or st["totals"]["active_days"] < 3:
        print("THIN_LOGS: only {} sessions over {} days. These logs are probably a fresh cloud/sandbox "
              "environment, not the user's year. Do not build a Wrapped from them; use chat history or a "
              "data export instead (see SKILL.md, Step 1).".format(st["totals"]["sessions"], st["totals"]["active_days"]),
              file=sys.stderr)
    if a.draft_slides:
        with open(a.draft_slides, "w", encoding="utf-8") as f:
            json.dump(draft_slides(st, a.lang), f, ensure_ascii=False, indent=2)
        print(f"Draft deck → {a.draft_slides}")


if __name__ == "__main__":
    main()
