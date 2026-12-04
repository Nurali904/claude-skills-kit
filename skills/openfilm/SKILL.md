---
name: openfilm
description: Make videos as web pages with OpenFilm (github.com/openfilm/openfilm). Use when the user types /openfilm, asks for a video, motion graphics, an animation, a launch film, an explainer, a music video, to edit, cut, check or render a film (film.html and pages with window.film), or to open OpenFilm or its Studio.
argument-hint: "[что снять / какой фильм открыть]"
---

# OpenFilm

Request from the user: $ARGUMENTS

Run `npx -y openfilm@latest` and follow the manual it prints: a page that names OpenFilm's own skills, how a film is
made, its media and its canvas. Read the one a task needs (`npx -y openfilm@latest skill <name>`) before you start it,
and run the manual again whenever you need it.

Notes for this machine:
- Requires Node 22.2+ and ffmpeg. ffmpeg/ffprobe live in ~/bin (no Homebrew): run commands with `export PATH="$HOME/bin:$PATH"` first.
- Put each new film in its own folder under the current project, then `npx -y openfilm@latest open <folder>` so the
  user can watch it in Studio (Chromium-based browser).
- Long renders (`openfilm render`) go in the background.
- If no request was given with /openfilm, ask the user (in Russian) what film to make or which film to open.

Upstream skill: https://github.com/openfilm/openfilm/blob/main/skills/openfilm/SKILL.md
