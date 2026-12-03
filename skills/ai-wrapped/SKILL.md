---
name: ai-wrapped
description: Build a "Claude Wrapped", a Spotify-Wrapped-style recap of the user's year with Claude, as an animated stories page (big numbers, top projects, top tools, busiest hours, streaks, an archetype and a shareable summary card). Works in Claude Code (reads local session logs in ~/.claude/projects), with a claude.ai data export (conversations.json or the .zip), or in claude.ai chat using the past-chats tools. Use this whenever the user asks for their Claude Wrapped, a year in review or yearly recap of their Claude or Claude Code usage, "my year with Claude", stats about how they used Claude this year, or wants something shareable about their Claude usage for social media, even if they never say the word "wrapped".
---

# Claude Wrapped

Turn a year of Claude usage into a short, punchy, shareable story: 10 to 14 full-screen slides that a person
taps through like Instagram stories, ending in a summary card they can screenshot.

The value is in two things: **real numbers** (computed, never guessed) and **a story about them** (captions,
an archetype, a couple of memorable moments). Scripts do the first; you do the second.

## Files in this skill

- `scripts/claude_code_stats.py`: scans Claude Code logs, prints `stats.json`, optionally a draft deck.
- `scripts/claude_export_stats.py`: same for a claude.ai data export (`.zip` or `conversations.json`).
- `scripts/render_wrapped.py`: injects a deck (`wrapped.json`) into `assets/wrapped_template.html` and
  writes one self-contained HTML page (no external requests, works offline, mobile-first).
- `scripts/render_video.py`: films the page into a vertical 1080x1920 MP4 with its music (for Reels/TikTok/Shorts).
- `assets/wrapped_template.html`: the stories player (Inter embedded, shader background, synthesized music).
  You should not need to edit it.

Below, `SKILL_DIR` means the folder this SKILL.md lives in.

## Step 1: pick the data source

Go with the best source you can reach and build the Wrapped. Do not stop to ask the user to choose: an
approximate Wrapped now, with one line offering a more precise one, beats a list of options.

1. **Export (Mode B)**: the user attached or points to a data export (`.zip` / `conversations.json`).
   Complete and exact, always the first choice when it exists.
2. **Claude Code logs (Mode A)**: only when the logs are really the user's history. Run the stats script
   and look at the totals. **If it finds fewer than ~5 sessions or ~3 active days, the logs are not the
   user's year**: you are almost certainly in a fresh cloud or sandbox environment (the Claude app, a
   web session, CI) whose `~/.claude/projects` holds little more than the current session. Discard them
   and move on; never build a Wrapped from them. If the user's own computer is connected (tools such as
   `device_bash` on a remote-devices bridge), run the script there instead: pipe it in with
   `python3 - --year ... < script` style stdin, without writing files into their folders.
3. **Chat history (Mode C)**: past-chat tools are available (named like `recent_chats` and
   `conversation_search`, possibly with a prefix such as `mcp__claude_ai__`; search your tools for them if
   they are deferred). Approximate but real. This is the normal path in the Claude app.
4. Nothing usable: only then ask, in two short lines, for the export (Settings > Privacy > Export data)
   or to run it from Claude Code on their own computer.

After Mode C, offer the export once at the end ("for exact numbers, send me your data export"), not before.
If the user said "Claude Code wrapped" and only chat history is reachable, say so in one line and offer
the chat Wrapped or running it from their computer.

Year: use the year the user names; otherwise the current year. If it is early January, ask whether they mean
the year that just ended. Timezone: use the user's time zone from your context (the environment usually
states it) and pass it as `--tz`; ask only if you truly have no idea, and never block on it.

## Step 2: get the numbers

**Mode A (Claude Code):**
```bash
python3 SKILL_DIR/scripts/claude_code_stats.py --year 2026 --tz Europe/Madrid \
  --out stats.json --draft-slides wrapped.json --lang es
```
**Mode B (export):**
```bash
python3 SKILL_DIR/scripts/claude_export_stats.py path/to/export.zip --year 2026 --tz Europe/Madrid \
  --out stats.json --draft-slides wrapped.json --lang es
```
Use `--lang` for the user's language (the draft supports `en` and `es`; for others, draft in `en` and
translate every string yourself). If the script reports 0 prompts, check the year and the log folder
(`--root`) before going further; an empty Wrapped is worse than asking.

**Mode C (chat history, no code needed):** you are estimating, so be honest about it (say "at least").
1. Call `recent_chats` once per month of the year with `after`/`before` set to that month's bounds and
   `n=20` (12 calls). A month that returns 20 means "20+", so treat counts as lower bounds and say "at least".
2. From titles and snippets, cluster the year into 4 to 6 themes (e.g. "Angular debugging", "training plans").
3. Run 2 or 3 `conversation_search` queries on the biggest themes to find one or two memorable moments
   (a launch, a bug finally fixed, a decision made). Paraphrase them; do not quote private text at length.
4. Write `stats.json` yourself with the same shape as Mode B (only the fields you actually know).

## Step 3: write the story

Read `stats.json` and edit `wrapped.json` (or write it from scratch in Mode C). The draft deck is a
skeleton: rewrite its captions so they sound like a friend who looked at your year, and fill every `TODO`
(the renderer warns if one is left).

What makes it good:
- **One idea per slide.** A big number with a short caption that gives it meaning
  ("4.212 prompts: about 11 a day, every day"). Comparisons and per-day math make numbers land.
- **Specific beats generic.** Use their real project names, file types, tools and hours.
  "Your top language was `.ts`, 1.204 edits" beats "You wrote lots of code".
- **An archetype that is earned by the data.** Pick a name and an emoji from the strongest signals and
  justify it in the description in one or two sentences. Some patterns:
  night_owl_share > 0.2 → "The Night Shift"; Bash dominates tools → "The Terminal Whisperer";
  many projects with few sessions each → "The Explorer"; one project dominates → "The Monogamist";
  high polite_words → "The Gentle Prompter"; lots of subagent/Task usage → "The Orchestrator";
  long average prompts → "The Spec Writer". Invent better ones when the data suggests them.
- **Two or three "moments"** as `text` or `quote` slides: the busiest day, the longest session,
  the first prompt of the year, a version jump (`first_version` → `last_version`), top words.
- **Warm, playful, never mocking.** Tease gently (3 a.m. sessions) but do not shame.
- Keep it to 10 to 14 slides. End with `summary` (4 to 6 stats, this is the screenshot card).

### Slide kinds (the template understands exactly these)

```jsonc
{ "year": 2026, "lang": "es", "name": "Albert",       // name is optional, shown on the intro
  "palette": "holo",                                   // background palette for the whole deck (see Look & feel)
  "slides": [
    { "kind": "intro",     "title": "Claude Wrapped *2026*", "subtitle": "...", "kicker": "optional" },
    { "kind": "statement", "text": "*1.106 prompts* te hicieron compañía", "caption": "Pero uno destacó. Empieza la cuenta atrás." },
    { "kind": "stat",      "label": "...", "value": 1234 /* or "3.1M" */, "caption": "..." },
    { "kind": "list",      "title": "...", "items": [{ "label": "training-track", "sub": "398 prompts · 55 sesiones", "emoji": "optional" }] },
    { "kind": "mosaic",    "title": "Una palabra destacó", "items": ["angular", "supabase", "..."], "highlight": 0, "caption": "..." },
    { "kind": "bars",      "title": "...", "items": [{ "label": "...", "value": 12 }], "caption": "..." },
    { "kind": "months",    "title": "...", "items": [{ "label": "Ene", "value": 10 }], "caption": "..." },  // 12 items
    { "kind": "hours",     "title": "...", "values": [0, 0, 1 /* 24 numbers */], "caption": "..." },
    { "kind": "archetype", "title": "...", "name": "...", "emoji": "🦉", "description": "..." },
    { "kind": "text",      "kicker": "...", "title": "...", "body": "..." },
    { "kind": "quote",     "kicker": "...", "quote": "...", "caption": "..." },
    { "kind": "summary",   "title": "...", "emoji": "🦉", "cover_label": "El Turno de Noche",
      "columns": [{ "title": "Top proyectos", "items": ["a", "b"] }, { "title": "Top herramientas", "items": ["Bash"] }],
      "stats": [{ "label": "Prompts", "value": 1106 }, { "label": "Tokens", "value": "148.7M" }], "footer": "Claude Wrapped 2026" }
]}
```
- Wrap words in `*asterisks*` in titles, captions, statements and descriptions to paint them in the accent colour.
  Use it for the one number or phrase that matters on each slide, not more.
- Numeric `value`s animate with a count-up and are formatted for `lang`; strings are shown as-is.
- `list` items get a generated "cover" tile (colour from the label, initials or `emoji` on top), like album art.
- `mosaic` is the countdown moment: a grid of tiles appears and the `highlight` item zooms out of it.
  Good for "your word / file type / project of the year". Give it 8 to 20 items.
- `summary` with `columns` is the share card (big cover with the archetype emoji and name, two top-5
  columns, two big numbers). Without `columns` it falls back to a simple grid of `stats`.

### Look & feel

The background is an animated, iridescent "liquid" shader drawn behind every slide (WebGL, with a CSS
fallback), plus film grain. It moves between slides so each one looks different while the deck stays coherent.
- Deck `palette` (or per-slide `palette`): `holo` (neon blue/green/red, default), `ember` (orange/pink),
  `aqua` (cyan/violet), `violet`, `lime`. Pick one that fits the person's year; keep one per deck unless asked.
- Per-slide `bg`: where the liquid sits. `full`, `edges`, `top`, `bottom`, `corner`, `calm`, `split`.
  Defaults are chosen by slide kind and leave a dark area for the text, so only override with a reason.
- Per-slide `hue` (0 to 1) shifts the colours along the palette.
- Deck `accent` (CSS colour, default coral `#ff8f7e`) and `base` (dark background, default `#1c1211`).
  If the user wants their brand colours, set these.
- Type is Inter (variable, embedded in the page, SIL OFL licence in `assets/fonts/`).

### Music

The page plays an original tech house loop (124 bpm, A minor) synthesized live with the Web Audio API: no audio
files and no licensed music, so the result is safe to post. It builds up over the first bars (drums, then
bass at bar 4, chords at bar 8) and has fills every 8 bars. Browsers only allow sound after a tap, so it
starts on the first tap and there is a speaker button (top right) to mute it.
Deck options: `"music": false` to turn it off, `"bpm": 120..128` to change the tempo.

## Step 4: render and deliver

```bash
python3 SKILL_DIR/scripts/render_wrapped.py wrapped.json claude-wrapped-2026.html
```

Then deliver it the best way the environment allows:
- If you can publish an artifact or HTML page, publish it (it is private until the user shares it).
- Otherwise send/present the HTML file. In Claude Code on a desktop, offer to open it (`open` / `xdg-open`).
- In Mode C without a shell, read `assets/wrapped_template.html`, replace `/*__WRAPPED_DATA__*/null`
  with the deck JSON yourself, and publish or present the result.

### Video (when the user wants something to post)

```bash
python3 SKILL_DIR/scripts/render_video.py claude-wrapped-2026.html claude-wrapped-2026.mp4
```
It films the page on a virtual clock (smooth whatever the machine), changes slide on the musical bar and
adds the same soundtrack rendered offline. Each slide lasts 2 to 4 bars (about 4 to 8 s); a 14-slide deck is
about one minute. Needs `playwright` (with chromium) and `ffmpeg`; install them if missing. On a machine without a
GPU it takes roughly 0.5 s per frame, so run it in the background and tell the user it is rendering.
`--size 720x1280` is faster; `--no-music` gives a silent cut.

In your reply give the two or three most fun facts and the archetype in a sentence or two; the page does the rest.

## Privacy

Everything is computed locally; the scripts make no network calls. Still, the page is meant to be shared, so
before publishing check the deck for things the user may not want public: client or employer project names,
private topics, prompt text. The first-prompt quote is included in `stats.json` unless `--no-text` is passed;
only put prompt text on a slide if it is harmless and short. When in doubt, swap a real name for a generic
one ("a client project") and tell the user you did.
