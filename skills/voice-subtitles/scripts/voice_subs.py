#!/usr/bin/env python3
"""Субтитры точно под голос.

Распознаёт речь через faster-whisper с временем каждого слова. Если есть текст
сценария, сверяет его со словами из распознавания: на экране будет твой
правильный текст, а время берётся из голоса. Пишет .srt и .ass, а с --burn
сразу вшивает субтитры в видео.

Примеры:
  python3 voice_subs.py voice.mp3 --script text.txt --lang ru --out subs
  python3 voice_subs.py video.mp4 --style shorts --burn video.mp4 --out video_subs
"""
import argparse, difflib, json, os, re, shutil, subprocess, sys, tempfile


def tool(name):
    p = shutil.which(name) or os.path.expanduser(f"~/bin/{name}")
    if not os.path.exists(p) and not shutil.which(name):
        sys.exit(f"Не найден {name}. Поставь ffmpeg (в нём есть и ffprobe).")
    return p


FF, FP = tool("ffmpeg"), tool("ffprobe")


def video_size(path):
    r = subprocess.run([FP, "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "json", path], capture_output=True, text=True)
    try:
        s = json.loads(r.stdout)["streams"][0]
        return int(s["width"]), int(s["height"])
    except (KeyError, IndexError, ValueError):
        return None


def norm(w):
    return re.sub(r"[^\w]", "", w.lower().replace("ё", "е"))


def transcribe(path, lang, model_name):
    import numpy as np
    from faster_whisper import WhisperModel
    # звук читаем сами через ffmpeg: так не зависим от версии PyAV
    raw = subprocess.run([FF, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)
    model = WhisperModel(model_name, device="auto", compute_type="int8")
    segs, info = model.transcribe(audio, language=lang, word_timestamps=True, vad_filter=True)
    words = [(w.word.strip(), w.start, w.end) for s in segs for w in (s.words or []) if w.word.strip()]
    print(f"Распознано слов: {len(words)} (язык {info.language})", file=sys.stderr)
    return words


def align(script_text, rec):
    """Ставит каждому слову сценария время из распознанных слов."""
    toks = script_text.split()
    sn = [norm(t) for t in toks]
    rn = [norm(w) for w, _, _ in rec]
    times = [None] * len(toks)
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, sn, rn, autojunk=False).get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                times[i1 + k] = (rec[j1 + k][1], rec[j1 + k][2])
        elif op == "replace":
            a, b = rec[j1][1], rec[j2 - 1][2]
            total = sum(max(len(t), 1) for t in toks[i1:i2])
            t = a
            for k in range(i1, i2):
                d = (b - a) * max(len(toks[k]), 1) / total
                times[k] = (t, t + d)
                t += d
    # слова, которых нет в голосе: делим время между соседями
    i = 0
    while i < len(toks):
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(toks) and times[j] is None:
            j += 1
        a = times[i - 1][1] if i > 0 else (times[j][0] if j < len(toks) else 0.0)
        b = times[j][0] if j < len(toks) else a + 0.3 * (j - i)
        total = sum(max(len(t), 1) for t in toks[i:j])
        t = a
        for k in range(i, j):
            d = (b - a) * max(len(toks[k]), 1) / total
            times[k] = (t, t + d)
            t += d
        i = j
    return [(toks[k], times[k][0], times[k][1]) for k in range(len(toks))]


def make_cues(words, max_chars, max_dur, pause=0.45):
    cues, cur = [], []
    for k, (w, a, b) in enumerate(words):
        if cur:
            text = " ".join(x[0] for x in cur)
            gap = a - cur[-1][2]
            ends_sentence = cur[-1][0][-1:] in ".!?…"
            ends_clause = cur[-1][0][-1:] in ",;:—"
            if (len(text) + 1 + len(w) > max_chars or gap > pause or a - cur[0][1] > max_dur
                    or (ends_sentence and len(text) > max_chars * 0.3)
                    or (ends_clause and len(text) > max_chars * 0.6)):
                cues.append(cur)
                cur = []
        cur.append((w, a, b))
    if cur:
        cues.append(cur)
    return cues


def ts_srt(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def ts_ass(t):
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def wrap(text, line):
    if len(text) <= line:
        return text
    spaces = [i for i, c in enumerate(text) if c == " "]
    i = min(spaces, key=lambda s: abs(s - len(text) / 2))
    return text[:i] + "\\N" + text[i + 1:]


def ends(cues, hold=0.25):
    out = []
    for n, c in enumerate(cues):
        end = c[-1][2] + hold
        if n + 1 < len(cues):
            end = min(end, cues[n + 1][0][1] - 0.02)
        out.append(max(end, c[0][1] + 0.4))
    return out


def write_srt(cues, path):
    with open(path, "w", encoding="utf-8") as f:
        for n, (c, end) in enumerate(zip(cues, ends(cues)), 1):
            f.write(f"{n}\n{ts_srt(c[0][1])} --> {ts_srt(end)}\n{' '.join(x[0] for x in c)}\n\n")


def write_ass(cues, path, style, W, H, font, upper):
    portrait = H > W
    if style == "shorts":
        size = int(W * (0.085 if portrait else 0.05))
        st = (f"Style: Sub,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,"
              f"-1,0,0,0,100,100,0,0,1,{max(3, size // 12)},2,2,60,60,{int(H * 0.28)},1")
    else:
        size = int(H * 0.041)
        st = (f"Style: Sub,{font},{size},&H00FFFFFF,&H00FFFFFF,&H30100E0E,&H00000000,"
              f"-1,0,0,0,100,100,0,0,3,{max(6, size // 4)},0,2,{int(W * 0.08)},{int(W * 0.08)},{int(H * 0.045)},1")
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "",
             "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
             "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
             "Alignment, MarginL, MarginR, MarginV, Encoding", st, "", "[Events]",
             "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    hi = "{\\c&H00E5FF&}"  # жёлтый для слова, которое звучит сейчас
    for c, end in zip(cues, ends(cues)):
        ws = [x[0].upper() if upper else x[0] for x in c]
        if style == "shorts":
            for k, (_, a, b) in enumerate(c):
                b2 = c[k + 1][1] if k + 1 < len(c) else end
                txt = " ".join((hi + w + "{\\c&HFFFFFF&}") if i == k else w for i, w in enumerate(ws))
                lines.append(f"Dialogue: 0,{ts_ass(a)},{ts_ass(b2)},Sub,,0,0,0,,{txt}")
        else:
            lines.append(f"Dialogue: 0,{ts_ass(c[0][1])},{ts_ass(end)},Sub,,0,0,0,,{wrap(' '.join(ws), 44)}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def burn(video, ass, out):
    d = tempfile.mkdtemp()
    shutil.copy(ass, os.path.join(d, "s.ass"))
    subprocess.run([FF, "-v", "error", "-y", "-i", os.path.abspath(video), "-vf", "subtitles=s.ass",
                    "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
                    "-c:a", "copy", os.path.abspath(out)], check=True, cwd=d)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", help="голос или видео с голосом")
    p.add_argument("--script", help="txt с текстом сценария (на экране будет он, время — из голоса)")
    p.add_argument("--lang", default=None, help="ru, en, kk… (по умолчанию определит сам)")
    p.add_argument("--model", default="small", help="tiny/base/small/medium/large-v3 (точнее = медленнее)")
    p.add_argument("--style", choices=["lesson", "shorts"], default="lesson",
                   help="lesson: две строки внизу на плашке; shorts: 1–3 крупных слова, текущее жёлтое")
    p.add_argument("--size", help="ширина x высота кадра, например 1080x1920 (иначе возьмёт из видео)")
    p.add_argument("--font", default="Arial")
    p.add_argument("--upper", action="store_true", help="все буквы заглавные")
    p.add_argument("--burn", help="видео, в которое вшить субтитры")
    p.add_argument("--out", default="subs", help="имя без расширения")
    a = p.parse_args()

    if a.size:
        W, H = map(int, a.size.lower().split("x"))
    else:
        W, H = video_size(a.burn or a.input) or (1920, 1080)

    words = transcribe(a.input, a.lang, a.model)
    if not words:
        sys.exit("В записи не нашлось речи.")
    if a.script:
        words = align(open(a.script, encoding="utf-8").read(), words)

    if a.style == "shorts":
        cues = make_cues(words, max_chars=16 if H > W else 26, max_dur=1.6, pause=0.3)
    else:
        cues = make_cues(words, max_chars=84, max_dur=6.0)

    write_srt(cues, a.out + ".srt")
    write_ass(cues, a.out + ".ass", a.style, W, H, a.font, a.upper)
    print(f"Готово: {a.out}.srt и {a.out}.ass, {len(cues)} субтитров, кадр {W}x{H}", file=sys.stderr)
    if a.burn:
        burn(a.burn, a.out + ".ass", a.out + ".mp4")
        print(f"Видео с субтитрами: {a.out}.mp4", file=sys.stderr)


if __name__ == "__main__":
    main()
