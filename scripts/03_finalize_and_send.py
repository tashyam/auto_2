import os
import subprocess
import requests

video_in = "work/kaggle_out/rendered.mp4"
audio_in = "work/voice.mp3"
final_out = "work/final_3d_video.mp4"

# Combine 3D visuals with voiceover (replace with BGM/SFX mix once you add audio files)
subprocess.run([
    "ffmpeg", "-y",
    "-i", video_in,
    "-i", audio_in,
    "-c:v", "copy",
    "-c:a", "aac", "-b:a", "192k",
    "-shortest",
    final_out
], check=True)

token = os.environ["TELEGRAM_BOT_TOKEN"]
chat_id = os.environ["TELEGRAM_CHAT_ID"]

url = f"https://api.telegram.org/bot{token}/sendVideo"
with open(final_out, "rb") as vf:
    resp = requests.post(
        url,
        data={"chat_id": chat_id, "caption": "Your automated 3D video is ready!"},
        files={"video": vf},
        timeout=120,
    )

print("Telegram response:", resp.status_code, resp.text)
resp.raise_for_status()
