---
description: Create a short pixel-art video from a scene description
argument-hint: <scene> [duration] [aspect or WxH] [fps] [style/palette] [format] [destination]
allowed-tools: Read, Write, Edit, Bash(node pixelvideo/render.mjs:*), Bash(sh outputs/*), Bash(ls:*)
---

Create a pixel-art video for this request:

$ARGUMENTS

If the request is empty, show the usage examples from `pixelvideo/README.md` and stop.

Work from the project root. Do not ask questions when a setting is missing: use the defaults, state them in one line, and continue.

## 1. Settings

| Setting | Default | Render flag |
| --- | --- | --- |
| Duration | 4 seconds | `--duration 5` |
| Frame | 16:9, 1920x1080, 320x180 art at x6 | `--aspect 9:16` or `--size 1280x720` |
| Frame rate | 24 fps (GIF: 12) | `--fps 30` |
| Style and palette | Pick one that suits the scene, up to 16 colours | `--palette gameboy` for a preset |
| Format | mp4 | `--format webm`, `gif`, `mov`, `frames` |
| Destination | `outputs/<slug>/<slug>.<format>` | `--out path/file.mp4` or `--out folder` |

Presets: `pico8`, `sunset`, `neon`, `gameboy`, `grayscale`, or a `#hex,#hex` list. For any other named style, choose the scene's own palette to match it.

The slug is 2-4 lowercase words from the scene, joined by hyphens. If `outputs/<slug>` already exists, use `<slug>-2`, `<slug>-3` and so on. Never replace earlier work.

## 2. Write the scene

Read `pixelvideo/README.md` for the scene API, then read the closest example in `pixelvideo/examples/` and write `outputs/<slug>/scene.mjs`.

- One clear idea with a beginning, a middle and an end. Keep the subject in frame when the video ends.
- Timing comes from `u` (0 to 1) or from seconds, so that a changed duration still works. Layout comes from `w` and `h`.
- Keep the palette to about 16 named colours in shade ramps. Up to 32 are allowed, more are refused.
- Draw backgrounds once. Build characters each frame from the same parts on a temporary canvas, then call `outline()`, so they stay consistent.
- Give motion anticipation, follow-through and contact shadows. Add one or two ambient details, and parallax when the camera moves.

## 3. Render and check

```bash
node pixelvideo/render.mjs outputs/<slug>/scene.mjs --duration <s> <other flags>
```

Read `outputs/<slug>/contact-sheet.png`. Fix the scene if the subject is hard to read, leaves the frame, jumps or clips, then render again with `--overwrite` added. Stop after three attempts and say what is still weak.

If a `WARNING` line appears, find out why before you finish.

## 4. Report

- Say a video exists only if the output ends with a `RENDERED <path>` line. Give that path, one sentence about the scene, and the settings you used, including any defaults.
- On exit code 3 (`NOT RENDERED`), say that no video was made. Give the frames folder and the exact command printed by the renderer.
- On any error, report it plainly. Do not claim a result.
- The video has no sound.
