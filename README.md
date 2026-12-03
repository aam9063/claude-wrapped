# Claude Wrapped

**Your year with Claude, Spotify-Wrapped style.** A skill for Claude and Claude Code that turns your usage into an animated stories page: big numbers, your top projects and tools, when you work, your longest streak, an archetype and a share card. It comes with its own tech house soundtrack and can export a vertical video for Reels, TikTok or Shorts.

![Claude Wrapped preview](docs/preview.jpg)

> Demo with made-up data. Watch the [demo video](docs/demo/claude-wrapped-demo.mp4) (with sound) or open the [demo page](docs/demo/claude-wrapped-demo.html) locally.

## What you get

- **A stories page** (one self-contained HTML file, works offline): tap or swipe through 10 to 14 full-screen slides.
- **Real numbers**: scripts compute the stats from your own data. Nothing is guessed and nothing leaves your machine.
- **A story about them**: Claude writes the captions, picks an archetype that your data earns ("The Night Shift" 🦉, "The Terminal Whisperer", ...) and finds a couple of memorable moments.
- **Look**: animated iridescent liquid backgrounds (WebGL shader), film grain, Inter type, generated cover tiles, a countdown mosaic and a share card.
- **Music**: an original tech house loop (124 bpm) synthesized live with the Web Audio API. No audio files, no licensed music, safe to post.
- **Video**: a 1080x1920 MP4 with the same music, slide changes on the beat.

## Where the data comes from

| You use | Source | Precision |
|---|---|---|
| Claude Code | local session logs in `~/.claude/projects` | exact |
| Claude (claude.ai) | your data export (Settings > Privacy > Export data), the `.zip` or `conversations.json` | exact |
| Claude (claude.ai), no export | your chat history, sampled month by month | approximate ("at least") |

## Install

### Claude Code (plugin)

```bash
claude plugin marketplace add aam9063/claude-wrapped
claude plugin install ai-wrapped@codewithalbert
```

Or copy the skill by hand:

```bash
git clone https://github.com/aam9063/claude-wrapped
cp -r claude-wrapped/skills/ai-wrapped ~/.claude/skills/
```

### Claude (claude.ai / desktop / mobile)

Download `ai-wrapped.skill` from the [latest release](https://github.com/aam9063/claude-wrapped/releases/latest) and upload it as a skill in Claude (skills must be enabled for your account or organization).

## Use

Just ask:

- "Make my Claude Wrapped 2026"
- "Hazme mi Claude Wrapped del año"
- "Here's my data export, give me my year with Claude" (attach the `.zip`)
- "Now turn it into a video for Instagram"

### Running the scripts yourself

```bash
cd skills/ai-wrapped
# 1. stats (Claude Code logs), plus a draft deck
python3 scripts/claude_code_stats.py --year 2026 --tz Europe/Madrid --out stats.json --draft-slides wrapped.json --lang en
#    or from a claude.ai export
python3 scripts/claude_export_stats.py export.zip --year 2026 --out stats.json --draft-slides wrapped.json --lang es
# 2. edit wrapped.json (fill the TODOs: archetype, themes), then render the page
python3 scripts/render_wrapped.py wrapped.json claude-wrapped-2026.html
# 3. optional: video (needs playwright + chromium and ffmpeg)
python3 scripts/render_video.py claude-wrapped-2026.html claude-wrapped-2026.mp4
```

The stats scripts only use the Python standard library (3.9+). The deck format, slide kinds, palettes and options are documented in [`skills/ai-wrapped/SKILL.md`](skills/ai-wrapped/SKILL.md), and [`examples/wrapped.example.json`](examples/wrapped.example.json) is a complete deck.

## Customise

- Palettes: `holo` (default), `ember`, `aqua`, `violet`, `lime`
- Your colours: `accent` and `base` in the deck
- Music: `"music": false` or `"bpm": 120`
- Background placement per slide: `full`, `edges`, `top`, `bottom`, `corner`, `calm`, `split`

## Privacy

Everything runs locally and the scripts make no network calls. The page is meant to be shared, though, so Claude checks the deck for client names, private topics or prompt text before publishing, and you can rename anything (`"a client project"`). Pass `--no-text` to keep every prompt out of the stats.

## Credits

Made by [Albert Alarcón](https://github.com/aam9063) . Inspired by Spotify Wrapped; not affiliated with Spotify or Anthropic. Type: [Inter](https://rsms.me/inter/) by Rasmus Andersson (SIL OFL 1.1). Code: MIT.

---

## En español

**Tu año con Claude, al estilo Spotify Wrapped.** Una skill para Claude y Claude Code que convierte tu uso en unas stories animadas: tus números, proyectos y herramientas top, cuándo trabajas, tu racha, tu arquetipo y una tarjeta para compartir. Lleva música tech house propia (generada en el navegador, sin derechos de autor) y exporta un vídeo vertical para Reels o TikTok.

- **Claude Code:** `claude plugin marketplace add aam9063/claude-wrapped` y después `claude plugin install ai-wrapped@codewithalbert`.
- **Claude (web, escritorio, móvil):** descarga `ai-wrapped.skill` de la [última release](https://github.com/aam9063/claude-wrapped/releases/latest) y súbela como skill.
- **Pídelo así:** "Hazme mi Claude Wrapped 2026" o "pásalo a vídeo para Instagram".

Todo se calcula en tu máquina y no sale nada de ella. Antes de publicar, Claude revisa que no aparezcan nombres de clientes ni temas privados.
