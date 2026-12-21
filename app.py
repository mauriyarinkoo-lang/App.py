import asyncio
import re
from io import BytesIO

import edge_tts
from flask import Flask, request, jsonify, send_file

app = Flask(__name__)

VOICES = {"male": "hi-IN-MadhurNeural", "female": "hi-IN-SwaraNeural"}

# इमोशन: (स्पीड, पिच, आवाज़, पहचान वाले शब्द)
EMOTIONS = {
    "खुश": ("+10%", "+10Hz", "+0%", "खुश खुशी शानदार अच्छा बधाई मज़ा मजा happy"),
    "उदास": ("-18%", "-10Hz", "-10%", "दुख दुखी रोना रोया रोने अकेला अकेली दर्द आंसू आँसू याद अफसोस sad"),
    "गुस्सा": ("+12%", "-4Hz", "+30%", "गुस्सा गुस्से धोखा नफरत बकवास बदतमीज़ angry"),
    "डर": ("+8%", "+12Hz", "-10%", "डर डरावना भूत खतरा बचाओ अंधेरा"),
    "मज़ाकिया": ("+14%", "+14Hz", "+0%", "मज़ाक मजाक हंसी हँसी मज़ेदार मजेदार हाहा"),
    "रोमांटिक": ("-10%", "+3Hz", "-5%", "प्यार मोहब्बत इश्क दिल जान love"),
    "उत्साहित": ("+18%", "+15Hz", "+20%", "वाह कमाल जबरदस्त ज़बरदस्त धमाकेदार जीत"),
    "सामान्य": ("+0%", "+0Hz", "+0%", ""),
}


def detect(sentence):
    words = re.findall(r"[\u0900-\u0963\u0971-\u097Fa-z]+", sentence.lower())
    scores = {name: sum(w in e[3].split() for w in words)
              for name, e in EMOTIONS.items()}
    best = max(scores, key=scores.get)
    if scores[best]:
        return best
    return "उत्साहित" if "!" in sentence else "सामान्य"


async def speak(parts, voice):
    async def one(text, emotion):
        rate, pitch, volume, _ = EMOTIONS[emotion]
        tts = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, volume=volume)
        return b"".join([c["data"] async for c in tts.stream() if c["type"] == "audio"])

    clips = await asyncio.gather(*(one(t, e) for t, e in parts))
    return BytesIO(b"".join(clips))


PAGE = """<!DOCTYPE html>
<html lang="hi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Aman Voice AI</title>
<style>
body{background:#14213d;color:#fff;font-family:sans-serif;max-width:600px;margin:auto;padding:16px}
textarea,select,button,a,audio{box-sizing:border-box;width:100%;margin-top:12px;font-size:17px;border-radius:10px}
textarea,select,button,a{padding:14px;border:0}
textarea{height:200px}
button,a{display:block;background:#fca311;color:#000;font-weight:bold;text-align:center;text-decoration:none}
[hidden]{display:none}
</style>
</head>
<body>
<h1>🎙️ Aman Voice AI</h1>
<textarea id="text" maxlength="4000" placeholder="अपनी स्क्रिप्ट यहाँ लिखें..."></textarea>
<select id="voice">
<option value="male">पुरुष आवाज़</option>
<option value="female">महिला आवाज़</option>
</select>
<button id="btn">आवाज़ बनाओ</button>
<p id="status"></p>
<audio id="player" controls hidden></audio>
<a id="down" download="Aman_Voice.mp3" hidden>⬇ MP3 डाउनलोड करें</a>
<script>
const $ = id => document.getElementById(id);
$("btn").onclick = async () => {
  $("btn").disabled = true;
  $("status").textContent = "आवाज़ बन रही है...";
  $("player").hidden = $("down").hidden = true;
  try {
    const r = await fetch("/generate", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text: $("text").value, voice: $("voice").value})
    });
    if (!r.ok) throw new Error((await r.json()).error);
    const url = URL.createObjectURL(await r.blob());
    $("player").src = $("down").href = url;
    $("player").hidden = $("down").hidden = false;
    $("status").textContent = "तैयार है!";
  } catch (e) {
    $("status").textContent = e.message;
  }
  $("btn").disabled = false;
};
</script>
</body>
</html>"""


@app.route("/")
def home():
    return PAGE


@app.route("/generate", methods=["POST"])
def generate():
    data = request.get_json(silent=True) or {}
    text = data.get("text", "").strip()
    if not text or len(text) > 4000:
        return jsonify(error="1 से 4000 अक्षर तक लिखें"), 400

    sentences = re.findall(r"[^।.!?\n]+[।.!?]*", text)
    parts = []
    for s in (s.strip() for s in sentences):
        if not re.search(r"\w", s):
            continue
        emotion = detect(s)
        if parts and parts[-1][1] == emotion:
            parts[-1][0] += " " + s
        else:
            parts.append([s, emotion])
    if not parts:
        return jsonify(error="कुछ शब्द लिखें"), 400

    try:
        audio = asyncio.run(speak(parts, VOICES.get(data.get("voice"), VOICES["male"])))
    except Exception as e:
        print(e)
        return jsonify(error="आवाज़ नहीं बनी। इंटरनेट चेक करें।"), 500
    return send_file(audio, mimetype="audio/mpeg")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)
