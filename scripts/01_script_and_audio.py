import os
import json
import asyncio
import subprocess
import edge_tts

os.makedirs("work", exist_ok=True)
NICHE = os.environ.get("NICHE", "Dark Mystery")
DURATION_SEC = int(os.environ.get("DURATION_SEC", "30"))

PROMPT = f"""
You are a viral 3D short-video director.
Create a compelling ~{DURATION_SEC}-second narration script for the niche: "{NICHE}".
Return ONLY valid JSON (no markdown fences) in this exact format:
{{
  "title": "Short catchy title",
  "niche": "{NICHE}",
  "characters": ["list of any characters, or empty list"],
  "segments": [
    {{
      "text": "Clean spoken sentence ONLY. No stage directions, no brackets.",
      "voice": "en-US-ChristopherNeural",
      "rate": "-5%",
      "pitch": "-2Hz",
      "pause_after_ms": 500,
      "visual_mood": "dark moody hallway with warm backlight",
      "camera_move": "slow_push_in"
    }}
  ]
}}
Rules:
- Keep total word count around {int(DURATION_SEC * 2.2)} words.
- Use natural punctuation and realistic pause_after_ms (300 to 900).
- Allowed camera_move values: slow_push_in, slow_orbit, pan_right, crane_up.
"""

def generate_json_script():
    # Try Gemini first
    gemini_key = os.environ.get("GEMINI_API_KEY")
    if gemini_key:
        try:
            from google import genai
            client = genai.Client(api_key=gemini_key)
            resp = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=PROMPT,
            )
            raw = resp.text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            return json.loads(raw)
        except Exception as e:
            print(f"Gemini failed ({e}), falling back to Groq...")

    # Fallback to Groq
    groq_key = os.environ.get("GROQ_API_KEY")
    if groq_key:
        from groq import Groq
        client = Groq(api_key=groq_key)
        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": PROMPT}],
            temperature=0.7,
        )
        raw = resp.choices[0].message.content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        return json.loads(raw)

    raise RuntimeError("Both Gemini and Groq failed or keys are missing.")

def get_audio_duration(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path
    ])
    return float(out.decode().strip())

async def build_audio(data):
    concat_lines = []
    timeline = []
    current_t = 0.0

    for i, seg in enumerate(data["segments"]):
        seg_mp3 = f"work/seg_{i}.mp3"
        silence_mp3 = f"work/sil_{i}.mp3"

        communicate = edge_tts.Communicate(
            text=seg["text"],
            voice=seg.get("voice", "en-US-ChristopherNeural"),
            rate=seg.get("rate", "-5%"),
            pitch=seg.get("pitch", "-2Hz"),
        )
        await communicate.save(seg_mp3)
        dur = get_audio_duration(seg_mp3)

        pause_sec = seg.get("pause_after_ms", 450) / 1000.0
        subprocess.run([
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
            "-t", str(pause_sec), "-q:a", "9", "-acodec", "libmp3lame", silence_mp3
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        concat_lines.append(f"file '{os.path.abspath(seg_mp3)}'")
        concat_lines.append(f"file '{os.path.abspath(silence_mp3)}'")

        timeline.append({
            "index": i,
            "start_sec": round(current_t, 2),
            "end_sec": round(current_t + dur + pause_sec, 2),
            "duration_sec": round(dur + pause_sec, 2),
            "text": seg["text"],
            "visual_mood": seg.get("visual_mood", "dramatic studio"),
            "camera_move": seg.get("camera_move", "slow_push_in"),
        })
        current_t += dur + pause_sec

    with open("work/concat.txt", "w") as f:
        f.write("\n".join(concat_lines))

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "work/concat.txt",
        "-c", "copy", "work/voice.mp3"
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    data["timeline"] = timeline
    data["total_duration_sec"] = round(current_t, 2)
    with open("work/scene_plan.json", "w") as f:
        json.dump(data, f, indent=2)

    print(f"Generated voice.mp3 ({current_t:.2f}s) with {len(timeline)} timed segments.")

if __name__ == "__main__":
    script_data = generate_json_script()
    asyncio.run(build_audio(script_data))
