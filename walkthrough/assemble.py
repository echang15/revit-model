"""Assemble the Dover walkthrough video from rendered frames + voiceover clips.

Usage:  python assemble.py            (voice the script, then build the video)
        python assemble.py --no-tts   (skip Voicebox; use audio already in voiceover/)
        python assemble.py --voice=Heart   (pick a Voicebox profile; default: VOICEBOX_VOICE, or Heart)
        python assemble.py --silent   (ignore audio, estimated hold times)

Step 1 (voiceover): each voiceover/<room>.txt is sent to the local Voicebox
server and saved as voiceover/<room>.wav. A clip is regenerated only when the
.txt is newer than its .wav. If Voicebox isn't running, it warns and carries on.

Each room hold lasts LEAD + voiceover length + TAIL. The voiceover for a room
starts LEAD seconds after the camera arrives. Rooms with no audio file yet use
an estimate from the script's word count (2.5 words/s).
Audio files: voiceover/<room>.wav|.mp3|.flac|.m4a, e.g. voiceover/03_kitchen.wav
"""
import json, os, pathlib, shutil, subprocess, sys, urllib.error, urllib.request
from PIL import Image

HERE = pathlib.Path(__file__).parent
FR = HERE / "frames"
VO = HERE / "voiceover"
OUT = HERE / "output"
WORK = OUT / "_work"
FPS = 30
W, H = 1920, 1080
LEAD, TAIL = 1.0, 1.8
ZOOM = 0.10  # peak extra zoom during a hold
VOICEBOX = "http://127.0.0.1:17493/v1/audio/speech"
VOICE = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--voice=")), os.environ.get("VOICEBOX_VOICE", "Heart"))  # Voicebox profile name
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"
ENC = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium", "-r", str(FPS)]


def run(args):
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def audio_for(name):
    for ext in (".wav", ".mp3", ".flac", ".m4a", ".ogg"):
        p = VO / f"{name}{ext}"
        if p.exists():
            return p
    return None


def voice_script():
    """Turn each voiceover/<room>.txt into voiceover/<room>.wav through Voicebox."""
    for txt in sorted(VO.glob("*.txt")):
        wav = txt.with_suffix(".wav")
        if wav.exists() and wav.stat().st_mtime >= txt.stat().st_mtime:
            print(f"vo  {txt.stem:<40} up to date")
            continue
        body = json.dumps({"model": "tts-1", "voice": VOICE, "response_format": "wav",
                           "input": txt.read_text(encoding="utf-8").strip()}).encode()
        req = urllib.request.Request(VOICEBOX, data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                data = r.read()
        except (urllib.error.URLError, OSError) as e:
            print(f"vo  WARNING: Voicebox unavailable ({e}); using existing audio/estimates")
            return
        tmp = wav.with_suffix(".wav.part")
        tmp.write_bytes(data)
        tmp.replace(wav)
        print(f"vo  {txt.stem:<40} -> {wav.name} ({duration(wav):.1f}s)")


def duration(p):
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


PHOTO = FR / "photoreal"
DISSOLVE = 0.8  # s to fade between the Revit still and its photoreal version


def hold_clip(still, seconds, dst):
    n = max(1, round(seconds * FPS))
    # upscale first so zoompan's integer pixel steps don't jitter
    zp = (f"scale=3840:2160,zoompan=z='1+{ZOOM}*sin(PI*on/{n})':"
          f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS}")
    photo = PHOTO / still.name
    if not photo.exists():
        run(["-i", str(still), "-vf", zp, "-frames:v", str(n), *ENC, str(dst)])
        return
    # same camera move on both; photoreal fades in after arrival and out before leaving
    d = seconds
    w = f"clip(min(T/{DISSOLVE}\\,({d:.3f}-T)/{DISSOLVE})\\,0\\,1)"
    fc = (f"[0:v]{zp},setpts=PTS-STARTPTS[p];[1:v]{zp},setpts=PTS-STARTPTS[r];"
          f"[p][r]blend=all_expr='A*{w}+B*(1-{w})'[v]")
    run(["-i", str(photo), "-i", str(still), "-filter_complex", fc, "-map", "[v]",
         "-frames:v", str(n), *ENC, str(dst)])


def move_clip(prev_still, files, next_still, seconds, dst, fps_render):
    tmp = WORK / "seq"
    shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
    seq = [prev_still] + [FR / f for f in files] + [next_still]
    for i, f in enumerate(seq):
        im = Image.open(f).convert("RGB")
        if im.size != (1280, 720):
            im = im.resize((1280, 720), Image.LANCZOS)
        im.save(tmp / f"{i:04d}.png")
    vf = (f"minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,"
          f"scale={W}:{H}:flags=lanczos")
    # drop the last output frame block (it's the next still, shown by the hold)
    n = max(1, round((len(seq) - 1) / fps_render * FPS))
    run(["-framerate", str(fps_render), "-i", str(tmp / "%04d.png"), "-vf", vf,
         "-frames:v", str(n), *ENC, str(dst)])


def main():
    silent = "--silent" in sys.argv
    if not silent and "--no-tts" not in sys.argv:
        voice_script()
    meta = json.loads((HERE / "segments.json").read_text())
    segs = meta["segments"]
    WORK.mkdir(parents=True, exist_ok=True)
    clips, cues, t = [], [], 0.0
    for i, s in enumerate(segs):
        if s["kind"] == "still":
            a = None if silent else audio_for(s["name"])
            speech = duration(a) if a else s["words"] / 2.5
            secs = LEAD + speech + TAIL
            dst = WORK / f"{i:02d}_hold_{s['name']}.mp4"
            hold_clip(FR / s["file"], secs, dst)
            cues.append(dict(room=s["name"], start=round(t + LEAD, 2),
                             speech=round(speech, 2), audio=str(a) if a else None))
        else:
            prev_still = FR / segs[i - 1]["file"]
            next_still = FR / segs[i + 1]["file"]
            missing = [f for f in s["files"] if not (FR / f).exists()]
            if missing:
                sys.exit(f"{len(missing)} move frames missing for {s['name']}, e.g. {missing[0]}")
            dst = WORK / f"{i:02d}_move.mp4"
            move_clip(prev_still, s["files"], next_still, s["seconds"], dst, meta["fps_render"])
        secs = duration(dst)
        clips.append(dst)
        t += secs
        print(f"{s['name']:<40} {secs:6.1f}s  (t={t:6.1f})")

    lst = WORK / "concat.txt"
    lst.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips))
    silent_mp4 = OUT / "dover_walkthrough_silent.mp4"
    run(["-f", "concat", "-safe", "0", "-i", str(lst),
         "-vf", f"fade=t=in:st=0:d=1,fade=t=out:st={t-1.5:.2f}:d=1.5", *ENC, str(silent_mp4)])

    with_audio = [c for c in cues if c["audio"]]
    final = OUT / "dover_walkthrough.mp4"
    if with_audio:
        args = ["-i", str(silent_mp4)]
        parts = []
        for k, c in enumerate(with_audio, start=1):
            args += ["-i", c["audio"]]
            ms = int(c["start"] * 1000)
            parts.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms}[a{k}]")
        mix = "".join(f"[a{k}]" for k in range(1, len(with_audio) + 1))
        fc = ";".join(parts) + f";{mix}amix=inputs={len(with_audio)}:normalize=0:duration=longest[aout]"
        run([*args, "-filter_complex", fc, "-map", "0:v", "-map", "[aout]",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{t:.2f}", str(final)])
    lines = ["# Voiceover cue sheet (seconds from video start)", "",
             "| Room | VO starts | Speech length | Audio |", "|---|---|---|---|"]
    for c in cues:
        lines.append(f"| {c['room']} | {c['start']:.2f} | {c['speech']:.1f}s | "
                     f"{pathlib.Path(c['audio']).name if c['audio'] else 'estimate (no file yet)'} |")
    (OUT / "cue_sheet.md").write_text("\n".join(lines) + "\n")
    print(f"\ntotal {t:.1f}s -> {silent_mp4}" + (f" and {final}" if with_audio else ""))


if __name__ == "__main__":
    main()
