#!/usr/bin/env python3
"""
Claude Wrapped: compute yearly stats from a claude.ai data export.

Get the export in Claude: Settings > Privacy > Export data. You receive a .zip by email;
it contains conversations.json. Pass either the .zip or the conversations.json.

Usage:
  python3 claude_export_stats.py export.zip --year 2026 --out stats.json
  python3 claude_export_stats.py conversations.json --year 2026 --out stats.json --draft-slides wrapped.json --lang es
"""
import argparse
import json
import os
import sys
import zipfile
from collections import Counter
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from claude_code_stats import POLITE_RE, STOPWORDS, WORD_RE, fmt, parse_ts, streak, top  # noqa: E402

try:
    from zoneinfo import ZoneInfo
except ImportError:
    ZoneInfo = None


def load_conversations(path):
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            name = next((n for n in z.namelist() if n.endswith("conversations.json")), None)
            if not name:
                sys.exit("conversations.json not found inside the zip")
            with z.open(name) as f:
                return json.load(f)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def msg_text(m):
    if m.get("text"):
        return m["text"]
    parts = []
    for b in m.get("content") or []:
        if isinstance(b, dict) and b.get("type") == "text":
            parts.append(b.get("text", ""))
    return "\n".join(parts)


def compute(convs, year, tz):
    months, weekdays, hours, day_msgs, words = Counter(), Counter(), Counter(), Counter(), Counter()
    titles, conv_sizes = [], []
    human_msgs = assistant_msgs = attachments = polite = 0
    lengths = []
    first = None
    for c in convs:
        msgs = c.get("chat_messages") or []
        in_year = 0
        for m in msgs:
            ts = parse_ts(m.get("created_at"), tz)
            if not ts or ts.year != year:
                continue
            sender = m.get("sender")
            if sender == "assistant":
                assistant_msgs += 1
                continue
            if sender != "human":
                continue
            in_year += 1
            human_msgs += 1
            text = msg_text(m)
            lengths.append(len(text))
            attachments += len(m.get("attachments") or []) + len(m.get("files") or [])
            polite += len(POLITE_RE.findall(text))
            months[ts.month] += 1
            weekdays[ts.weekday()] += 1
            hours[ts.hour] += 1
            day_msgs[ts.date()] += 1
            for w in WORD_RE.findall(text.lower()):
                if w not in STOPWORDS and not w.isdigit():
                    words[w] += 1
        if in_year:
            created = parse_ts(c.get("created_at"), tz)
            name = (c.get("name") or "").strip() or "(untitled)"
            titles.append({"date": created.date().isoformat() if created else None, "name": name})
            conv_sizes.append((in_year, name))
            if created and (first is None or created < first[0]):
                first = (created, name)

    week_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    total = human_msgs
    busiest = max(day_msgs.items(), key=lambda kv: kv[1], default=None)
    longest = max(conv_sizes, default=None)
    titles.sort(key=lambda t: t["date"] or "")
    return {
        "source": "claude-chat-export",
        "year": year,
        "totals": {
            "conversations": len(titles),
            "messages_sent": human_msgs,
            "replies_received": assistant_msgs,
            "active_days": len(day_msgs),
            "attachments": attachments,
            "polite_words": polite,
        },
        "by_month": [{"label": month_names[m - 1], "value": months.get(m, 0)} for m in range(1, 13)],
        "by_weekday": [{"label": week_names[d], "value": weekdays.get(d, 0)} for d in range(7)],
        "by_hour": [hours.get(h, 0) for h in range(24)],
        "top_words": top(words, 20),
        "highlights": {
            "busiest_month": month_names[max(months, key=months.get) - 1] if months else None,
            "busiest_weekday": week_names[max(weekdays, key=weekdays.get)] if weekdays else None,
            "peak_hour": max(hours, key=hours.get) if hours else None,
            "busiest_day": {"date": busiest[0].isoformat(), "messages": busiest[1]} if busiest else None,
            "longest_streak": streak(set(day_msgs)),
            "longest_conversation": {"name": longest[1], "messages": longest[0]} if longest else None,
            "first_chat_of_year": {"date": first[0].date().isoformat(), "name": first[1]} if first else None,
            "night_owl_share": round(sum(v for h, v in hours.items() if h < 6) / total, 3) if total else 0,
            "weekend_share": round((weekdays[5] + weekdays[6]) / total, 3) if total else 0,
            "avg_message_chars": round(sum(lengths) / len(lengths)) if lengths else 0,
        },
        # Conversation titles, so Claude can cluster the year's themes. Stays local.
        "titles": titles,
    }


def draft_slides(st, lang):
    es = lang.startswith("es")
    T = (lambda e, s: s) if es else (lambda e, s: e)
    es_months = dict(zip(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
                         ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]))
    M = (lambda m: es_months.get(m, m)) if es else (lambda m: m)
    by_month = [{"label": M(i["label"]), "value": i["value"]} for i in st["by_month"]]
    t, h = st["totals"], st["highlights"]
    slides = [
        {"kind": "intro", "title": f"Claude Wrapped *{st['year']}*", "subtitle": T("Your year with Claude", "Tu año con Claude")},
        {"kind": "statement", "text": T(f"*{t['conversations']} conversations* kept you company",
                                        f"*{t['conversations']} conversaciones* te hicieron compañía"),
         "caption": T("But some themes rose above the rest.", "Pero algunos temas destacaron sobre el resto.")},
        {"kind": "list", "title": T("Your top themes", "Tus temas del año"),
         "items": [{"label": "TODO theme", "sub": "TODO"}]},
        {"kind": "stat", "label": T("Messages you sent", "Mensajes que enviaste"), "value": t["messages_sent"],
         "caption": T(f"over *{t['active_days']} days*", f"repartidos en *{t['active_days']} días*")},
    ]
    if st["top_words"]:
        slides.append({"kind": "mosaic", "title": T("One word stood out", "Una palabra destacó"),
                       "items": [w["label"] for w in st["top_words"]], "highlight": 0,
                       "caption": T(f"{st['top_words'][0]['value']} times", f"{st['top_words'][0]['value']} veces")})
    slides += [
        {"kind": "months", "title": T("Your year, month by month", "Tu año, mes a mes"), "items": by_month,
         "caption": T(f"*{h['busiest_month']}* was your peak", f"*{M(h['busiest_month'])}* fue tu mes más intenso")},
        {"kind": "hours", "title": T("When you talk to Claude", "Cuándo hablas con Claude"), "values": st["by_hour"],
         "caption": T(f"Peak hour: *{h['peak_hour']}:00*", f"Hora punta: *{h['peak_hour']}:00*")},
    ]
    if h["longest_conversation"]:
        lc = h["longest_conversation"]
        slides.append({"kind": "stat", "label": T("Your longest chat", "Tu chat más largo"), "value": lc["messages"],
                       "caption": T(f"messages in “{lc['name']}”", f"mensajes en «{lc['name']}»")})
    if h["longest_streak"].get("days"):
        slides.append({"kind": "stat", "label": T("Longest streak", "Racha más larga"), "value": h["longest_streak"]["days"],
                       "caption": T("days in a row", "días seguidos")})
    slides += [
        {"kind": "archetype", "title": T("Your archetype", "Tu arquetipo"), "name": "TODO", "emoji": "✨", "description": "TODO"},
        {"kind": "summary", "title": f"Claude Wrapped {st['year']}", "emoji": "✨", "cover_label": "TODO archetype name",
         "columns": [{"title": T("Top themes", "Top temas"), "items": ["TODO"]},
                     {"title": T("Top words", "Top palabras"), "items": [w["label"] for w in st["top_words"][:5]]}],
         "stats": [{"label": T("Messages", "Mensajes"), "value": t["messages_sent"]},
                   {"label": T("Peak month", "Mes top"), "value": M(h["busiest_month"]) if h["busiest_month"] else "-"}],
         "footer": f"Claude Wrapped {st['year']}"},
    ]
    return {"year": st["year"], "lang": lang, "name": "", "palette": "holo", "slides": slides}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("export", help="data export .zip or conversations.json")
    ap.add_argument("--year", type=int, default=datetime.now().year)
    ap.add_argument("--tz", help="IANA timezone, e.g. Europe/Madrid")
    ap.add_argument("--out", default="stats.json")
    ap.add_argument("--draft-slides")
    ap.add_argument("--lang", default="en")
    a = ap.parse_args()
    tz = ZoneInfo(a.tz) if (a.tz and ZoneInfo) else None
    st = compute(load_conversations(a.export), a.year, tz)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)
    print(f"{st['totals']['conversations']} conversations · {st['totals']['messages_sent']} messages in {a.year} → {a.out}")
    if a.draft_slides:
        with open(a.draft_slides, "w", encoding="utf-8") as f:
            json.dump(draft_slides(st, a.lang), f, ensure_ascii=False, indent=2)
        print(f"Draft deck → {a.draft_slides}")


if __name__ == "__main__":
    main()
