#!/usr/bin/env python3
"""Бесплатная офлайн-озвучка на русском (Piper). Без ключей и регистрации.

  voiceover.py "Текст" -o voice.mp3
  voiceover.py -f script.txt -o voice.mp3 --voice irina --speed 1.05 --music music.mp3

Голоса: dmitri (мужской, по умолчанию), ruslan (мужской), irina (женский), denis (мужской).
При первом запуске голос скачивается в ~/.claude/skills/voiceover/voices (~20–60 МБ).
Нужны Python 3.9+ и ffmpeg. Движок piper-tts скрипт ставит сам при первом запуске.
"""
import warnings; warnings.filterwarnings("ignore", category=DeprecationWarning)
import argparse, os, shutil, subprocess, sys, tempfile, urllib.request, wave
from pathlib import Path

VOICES = {"dmitri": "dmitri", "ruslan": "ruslan", "irina": "irina", "denis": "denis"}
HOME = Path.home() / ".claude/skills/voiceover/voices"
HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/{n}/medium/ru_RU-{n}-medium.onnx"


def ffmpeg():
    for p in (shutil.which("ffmpeg"), str(Path.home() / "bin/ffmpeg"), "/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if p and Path(p).exists():
            return p
    sys.exit("Нет ffmpeg. Поставь его (Claude сделает это сам) и запусти снова.")


def download(url, dst):
    """Качает во временный файл и проверяет размер — оборванная загрузка не останется.
    Сначала через curl (есть на Mac и Windows 10+, не спотыкается о сертификаты), иначе через Python."""
    tmp = dst.with_suffix(dst.suffix + ".part")
    curl = shutil.which("curl")
    for attempt in range(3):
        try:
            if curl:
                subprocess.run([curl, "-fL", "--retry", "2", "-s", "-o", str(tmp), url], check=True)
                need = 0
            else:
                with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
                    need = int(r.headers.get("Content-Length") or 0)
                    shutil.copyfileobj(r, f, 1 << 20)
            if need and tmp.stat().st_size != need:
                raise IOError(f"скачано {tmp.stat().st_size} из {need} байт")
            if dst.suffix == ".onnx" and tmp.stat().st_size < 5_000_000:
                raise IOError("файл голоса слишком маленький")
            tmp.replace(dst); (dst.parent / (dst.name + ".ok")).write_text(str(dst.stat().st_size))
            return
        except Exception as e:
            print(f"  ошибка загрузки ({e}), пробую ещё раз…", file=sys.stderr)
    sys.exit(f"Не удалось скачать {url}. Проверь интернет и запусти снова.")


def voice_path(name):
    HOME.mkdir(parents=True, exist_ok=True)
    m = HOME / f"ru_RU-{name}-medium.onnx"
    for url, dst in ((HF.format(n=name), m), (HF.format(n=name) + ".json", Path(str(m) + ".json"))):
        if not (dst.exists() and (dst.parent / (dst.name + ".ok")).exists()):
            print(f"Скачиваю голос {name}: {dst.name} (один раз)…", file=sys.stderr)
            download(url, dst)
    return m


def ensure_piper():
    """Если piper-tts нет — сам ставит его в отдельное окружение и перезапускается оттуда."""
    import importlib.util
    if importlib.util.find_spec("piper"):
        return
    venv = HOME.parent / ".venv"; py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if Path(sys.prefix).resolve() == venv.resolve():
        sys.exit("Не получилось поставить piper-tts. Попроси Claude: «поставь piper-tts в ~/.claude/skills/voiceover/.venv».")
    if not py.exists():
        print("Первый запуск: ставлю движок озвучки piper-tts (1–2 минуты)…", file=sys.stderr)
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        subprocess.run([str(py), "-m", "pip", "install", "-q", "piper-tts"], check=True)
    os.execv(str(py), [str(py), *sys.argv])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("text", nargs="?", help="текст (или -f файл)")
    ap.add_argument("-f", "--file", help="файл с текстом")
    ap.add_argument("-o", "--out", default="voice.mp3", help="куда сохранить (.mp3 или .wav)")
    ap.add_argument("--voice", default="dmitri", choices=VOICES)
    ap.add_argument("--speed", type=float, default=1.0, help="1.1 — быстрее, 0.9 — медленнее")
    ap.add_argument("--pause", type=float, default=0.35, help="пауза между предложениями, сек")
    ap.add_argument("--music", help="фоновая музыка: подложить тихо под голос")
    ap.add_argument("--music-db", type=float, default=-20, help="громкость музыки, дБ (по умолчанию -20)")
    a = ap.parse_args()
    text = Path(a.file).read_text(encoding="utf-8") if a.file else a.text
    if not text or not text.strip():
        sys.exit("Нет текста. Передай его строкой или через -f файл.txt")
    ensure_piper()
    from piper import PiperVoice
    from piper.config import SynthesisConfig
    voice = PiperVoice.load(str(voice_path(a.voice)))
    tmp = Path(tempfile.mkdtemp()); raw = tmp / "raw.wav"
    cfg = SynthesisConfig(length_scale=1.0 / a.speed)
    sr = voice.config.sample_rate; gap = b"\x00\x00" * int(sr * a.pause)
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        for para in [p.strip() for p in text.split("\n") if p.strip()]:
            for chunk in voice.synthesize(para, syn_config=cfg):
                w.writeframes(chunk.audio_int16_bytes); w.writeframes(gap)
    ff = ffmpeg(); out = Path(a.out)
    if a.music:
        flt = (f"[1:a]volume={a.music_db}dB,aloop=loop=-1:size=2e9[m];[0:a]apad=pad_dur=1[v];"
               f"[v][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5[a]")
        cmd = [ff, "-y", "-v", "error", "-i", str(raw), "-i", a.music, "-filter_complex", flt, "-map", "[a]"]
    else:
        cmd = [ff, "-y", "-v", "error", "-i", str(raw), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11"]
    cmd += (["-c:a", "libmp3lame", "-q:a", "2"] if out.suffix.lower() == ".mp3" else []) + ["-ar", "44100", str(out)]
    subprocess.run(cmd, check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"Готово: {out.resolve()}")


if __name__ == "__main__":
    main()
