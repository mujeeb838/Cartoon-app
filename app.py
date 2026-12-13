import os, json, uuid, asyncio, threading, requests
from urllib.parse import quote
from flask import Flask, request, jsonify, send_from_directory
import anthropic, edge_tts
from moviepy.editor import (ImageClip, AudioFileClip, CompositeVideoClip,
                            concatenate_videoclips)

app = Flask(__name__, static_folder=None)
client = anthropic.Anthropic()  # ANTHROPIC_API_KEY env variable chahiye
JOBS, OUT = {}, "output"
os.makedirs(OUT, exist_ok=True)
VOICES = {"hindi": "hi-IN-SwaraNeural", "urdu": "ur-PK-UzmaNeural",
          "english": "en-US-JennyNeural"}
W, H = 720, 1280

def make_script(prompt, lang):
    msg = client.messages.create(
        model="claude-sonnet-4-6", max_tokens=2000,
        messages=[{"role": "user", "content":
            f"Write a short kids cartoon story (5 scenes) for: {prompt}\n"
            f"Narration language: {lang}. Reply ONLY JSON: "
            '{"scenes":[{"narration":"...","image_prompt":"english cartoon scene description"}]}'}])
    t = msg.content[0].text.replace("```json", "").replace("```", "").strip()
    return json.loads(t)["scenes"]

def make_image(desc, path):
    url = (f"https://image.pollinations.ai/prompt/"
           f"{quote('cartoon style, colorful, ' + desc)}?width={W}&height={H}&nologo=true")
    r = requests.get(url, timeout=120); r.raise_for_status()
    open(path, "wb").write(r.content)

def make_voice(text, lang, path):
    asyncio.run(edge_tts.Communicate(text, VOICES[lang]).save(path))

def build(job, prompt, lang):
    try:
        scenes = make_script(prompt, lang); clips = []
        for i, s in enumerate(scenes):
            JOBS[job] = f"Scene {i+1}/{len(scenes)} ban raha hai..."
            img, aud = f"{OUT}/{job}_{i}.jpg", f"{OUT}/{job}_{i}.mp3"
            make_image(s["image_prompt"], img); make_voice(s["narration"], lang, aud)
            a = AudioFileClip(aud)
            c = (ImageClip(img).set_duration(a.duration + 0.5)
                 .resize(lambda t: 1 + 0.05 * t).set_position("center"))
            clips.append(CompositeVideoClip([c], size=(W, H)).set_audio(a))
        JOBS[job] = "Video jod rahe hain..."
        final = f"{OUT}/{job}.mp4"
        concatenate_videoclips(clips).write_videofile(final, fps=24, logger=None)
        JOBS[job] = "done"
    except Exception as e:
        JOBS[job] = f"error: {e}"

@app.post("/create")
def create():
    d = request.json; job = uuid.uuid4().hex[:8]; JOBS[job] = "Shuru..."
    threading.Thread(target=build, args=(job, d["prompt"], d["lang"])).start()
    return jsonify(job=job)

@app.get("/status/<job>")
def status(job): return jsonify(status=JOBS.get(job, "unknown"))

@app.get("/video/<job>")
def video(job): return send_from_directory(OUT, f"{job}.mp4")

@app.get("/manifest.json")
def manifest(): return send_from_directory(".", "manifest.json")

@app.get("/sw.js")
def sw(): return send_from_directory(".", "sw.js", mimetype="application/javascript")

@app.get("/<name>.png")
def icon(name):
    if name not in ("icon-192", "icon-512"): return "", 404
    return send_from_directory(".", name + ".png")

@app.get("/")
def home(): return send_from_directory(".", "index.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
