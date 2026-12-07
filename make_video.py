"""Build the Astral Age pilot video and its keyframes sheet.

Original production for make.fun's "Astral Age Sprint" bounty.
- Shot stills in shots/ were generated for this entry (prompts in PROMPTS.md).
- This program animates each still with a slow camera move (ffmpeg zoompan),
  crossfades the eight shots, synthesizes an original New Age pad soundtrack
  from sine partials (no samples, no borrowed music), muxes H.264 + AAC,
  and makes keyframes.jpg with the exact commands from the bounty RULES.
Run: python3 make_video.py
"""
import math
import os
import struct
import subprocess
import wave

ROOT = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(ROOT, "build")
SHOTS = os.path.join(ROOT, "shots")
FPS = 30
SHOT_SECONDS = 7.0
XFADE = 0.6
N_SHOTS = 8
TOTAL = N_SHOTS * SHOT_SECONDS - (N_SHOTS - 1) * XFADE  # 51.8s

# Camera move per shot: (zoompan z expression, x expression, y expression)
MOVES = [
    ("min(1+0.0009*on,1.19)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),          # push in
    ("min(1+0.0006*on,1.13)", "(iw-iw/zoom)*on/210", "ih/2-(ih/zoom/2)"),       # pan right
    ("min(1+0.0011*on,1.23)", "iw/2-(iw/zoom/2)", "ih*0.62-(ih/zoom/2)"),       # push in, low
    ("1.16-0.0006*on", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),                  # pull out
    ("min(1+0.0008*on,1.17)", "iw/2-(iw/zoom/2)", "ih*0.40-(ih/zoom/2)"),       # push in, high
    ("min(1+0.0010*on,1.21)", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(1-on/210)"),   # rise
    ("min(1+0.0005*on,1.11)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),          # title, slow push
    ("1.20-0.0008*on", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),                  # pull out, bookend
]


def run(cmd):
    print("+", " ".join(cmd[:6]), "...")
    subprocess.run(cmd, check=True)


def build_shot_clips():
    os.makedirs(BUILD, exist_ok=True)
    clips = []
    for i in range(N_SHOTS):
        src = os.path.join(SHOTS, f"shot{i + 1}.webp")
        out = os.path.join(BUILD, f"clip{i + 1}.mp4")
        z, x, y = MOVES[i]
        vf = (
            "scale=2160:3840:force_original_aspect_ratio=increase,"
            "crop=2160:3840,"
            f"zoompan=z='{z}':x='{x}':y='{y}':d={int(SHOT_SECONDS * FPS)}:s=1080x1920:fps={FPS},"
            "eq=saturation=1.06,format=yuv420p"
        )
        run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", src,
             "-vf", vf, "-t", str(SHOT_SECONDS), "-r", str(FPS),
             "-c:v", "libx264", "-preset", "medium", "-crf", "19", out])
        clips.append(out)
    return clips


def synth_audio(path):
    """Original ambient pad: slow chords + gentle arpeggio, sine partials only."""
    sr = 44100
    chords = [
        [110.00, 164.81, 220.00, 261.63, 329.63],   # Am
        [87.31, 130.81, 174.61, 220.00, 329.63],    # Fmaj7
        [98.00, 146.83, 196.00, 246.94, 293.66],    # Cmaj7-ish (G bass)
        [98.00, 164.81, 196.00, 293.66, 392.00],    # G6
        [110.00, 164.81, 220.00, 261.63, 329.63],   # Am
        [87.31, 130.81, 174.61, 220.00, 329.63],    # Fmaj7
        [130.81, 196.00, 261.63, 329.63, 392.00],   # C
        [110.00, 164.81, 220.00, 329.63, 440.00],   # Am, brighter close
    ]
    seg = TOTAL / len(chords)
    n = int(TOTAL * sr)
    samples = [0.0] * n

    def chord_gain(t, start):
        fade = 1.6
        if t < start or t > start + seg + fade:
            return 0.0
        if t < start + fade:
            return (t - start) / fade
        if t > start + seg:
            return max(0.0, 1.0 - (t - start - seg) / fade)
        return 1.0

    for ci, chord in enumerate(chords):
        start = ci * seg
        lo = max(0, int(start * sr))
        hi = min(n, int((start + seg + 1.6) * sr))
        for idx in range(lo, hi):
            t = idx / sr
            g = chord_gain(t, start)
            if g <= 0:
                continue
            trem = 0.85 + 0.15 * math.sin(2 * math.pi * 0.07 * t + ci)
            v = 0.0
            for fi, f in enumerate(chord):
                v += math.sin(2 * math.pi * f * t + fi * 0.7)
                v += 0.35 * math.sin(2 * math.pi * f * 2 * t + fi)
                v += 0.12 * math.sin(2 * math.pi * f * 3.01 * t)
            samples[idx] += v * g * trem * 0.055

    # Gentle arpeggio plucks from chord tones, deterministic pattern.
    pattern = [4, 2, 3, 1, 4, 3, 2, 4, 1, 3, 4, 2]
    step = 0.46
    k = 0
    t0 = 0.8
    while t0 < TOTAL - 1.0:
        ci = min(len(chords) - 1, int(t0 / seg))
        f = chords[ci][pattern[k % len(pattern)]] * 2
        start_i = int(t0 * sr)
        length = int(1.4 * sr)
        for j in range(length):
            idx = start_i + j
            if idx >= n:
                break
            tt = j / sr
            env = math.exp(-3.2 * tt) * min(1.0, tt / 0.02)
            samples[idx] += env * 0.16 * (
                math.sin(2 * math.pi * f * tt) + 0.3 * math.sin(2 * math.pi * f * 2 * tt)
            )
        t0 += step
        k += 1

    # Master fade in/out and soft limiting.
    out = []
    for idx, v in enumerate(samples):
        t = idx / sr
        fade = min(1.0, t / 2.5) * min(1.0, max(0.0, (TOTAL - t) / 3.5))
        v = math.tanh(v * fade * 1.4) * 0.82
        out.append(int(max(-1.0, min(1.0, v)) * 32767))

    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", s) for s in out))
    print("audio:", path)


def assemble(clips, audio, video_out):
    inputs = []
    for c in clips:
        inputs += ["-i", c]
    inputs += ["-i", audio]
    parts = []
    prev = "0:v"
    for i in range(1, N_SHOTS):
        offset = i * (SHOT_SECONDS - XFADE)
        label = f"v{i}"
        parts.append(f"[{prev}][{i}:v]xfade=transition=fade:duration={XFADE}:offset={offset:.2f}[{label}]")
        prev = label
    parts.append(f"[{prev}]fade=t=in:st=0:d=0.8,fade=t=out:st={TOTAL - 1.2:.2f}:d=1.2[vout]")
    fc = ";".join(parts)
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fc,
         "-map", "[vout]", "-map", f"{N_SHOTS}:a",
         "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
         "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
         "-t", f"{TOTAL:.2f}", "-movflags", "+faststart", video_out])


def make_sheet(video):
    # Exact commands from the bounty RULES.
    dur = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
        capture_output=True, text=True, check=True).stdout.strip()
    d = float(dur)
    for i in range(8):
        t = (i + 0.5) * d / 8
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", video,
             "-frames:v", "1",
             "-vf", "scale=248:441:force_original_aspect_ratio=decrease,pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
             os.path.join(BUILD, f"still-{i}.png")])
    sheet = os.path.join(ROOT, "keyframes.jpg")
    run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(BUILD, "still-%d.png"),
         "-vf", "tile=4x2:padding=4:color=black", "-frames:v", "1", "-q:v", "3", sheet])
    size = os.path.getsize(sheet)
    if size > 1048576:
        run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(BUILD, "still-%d.png"),
             "-vf", "tile=4x2:padding=4:color=black", "-frames:v", "1", "-q:v", "8", sheet])
        size = os.path.getsize(sheet)
    print("keyframes.jpg bytes:", size)


def main():
    clips = build_shot_clips()
    audio = os.path.join(BUILD, "soundtrack.wav")
    synth_audio(audio)
    video = os.path.join(ROOT, "video.mp4")
    assemble(clips, audio, video)
    make_sheet(video)
    print("done:", video)


if __name__ == "__main__":
    main()
