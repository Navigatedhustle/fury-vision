from pathlib import Path
import ctypes as c, wave, re, numpy as np

prompts = [
    "I noticed a possible fall. Can you tell me what happened?",
    "Do you need help? Please say yes or no.",
    "I've flagged this for review. This is a demo. No call was made.",
]


def make(text, path):
    lib = c.CDLL("libespeak-ng.so.1")
    rate = lib.espeak_Initialize(2, 0, None, 0)
    data = []

    @c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
    def collect(ptr, n, events):
        if ptr and n:
            data.append(c.string_at(ptr, 2 * n))
        return 0

    lib.espeak_SetSynthCallback(collect)
    lib.espeak_SetVoiceByName(b"en-us")
    s = text.encode()
    lib.espeak_Synth(s, len(s) + 1, 0, 1, 0, 1, 0, None)
    with wave.open(path, "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", ""))
        w.writeframes(b"".join(data))


def classify(t, confirmation=False):
    t = (
        re.sub("[^a-z0-9 ]", "", t.lower())
        .strip()
        .replace("im ", "i am ")
        .replace(" ok ", " okay ")
    )
    if any(
        phrase in t
        for phrase in ("do you need help", "are you okay", "did you fall", "please say", "what happened", "possible fall")
    ):
        return "Unclear"
    if confirmation and t in ("yes", "yes please", "yeah", "please", "please do", "yes i do"):
        return "Help requested"
    if confirmation and t in ("no", "no thanks", "no thank you", "no i dont"):
        return "Declined help"
    if re.search(
        r"\b(not (ok|okay|fine)|need (some )?help|help me|cant get up|cannot get up|call (an ambulance|for help|911|emergency services)|please help|send help)\b", t
    ) and not re.search(r"\b(dont|do not|or|say|never|no need)\b", t):
        return "Help requested"
    if t == "help":
        return "Help requested"
    if t in ("i am okay", "i am ok", "i am fine", "okay", "ok", "yes i am okay"):
        return "Reports okay"
    return "Unclear"


class ASR:
    def __init__(self):
        import sherpa_onnx as so

        path = next(Path("models").glob("sherpa*"))
        self.r = so.OfflineRecognizer.from_transducer(
            tokens=str(path / "tokens.txt"),
            num_threads=3,
            model_type="nemo_transducer",
            **{
                k: str(path / (k + ".int8.onnx"))
                for k in ["encoder", "decoder", "joiner"]
            },
        )

    def run(self, data):
        x = np.frombuffer(data, "<i2").astype("f") / 32768
        if len(x) < 4000 or abs(x).max() < 0.025:
            return ""
        s = self.r.create_stream()
        s.accept_waveform(16000, x)
        self.r.decode_stream(s)
        return s.result.text.strip()


if __name__ == "__main__":
    import subprocess

    for j, t in enumerate(prompts + ["I need help.", "I'm okay.", "I'm not okay."]):
        make(t, f"state/{j}.wav")
    a = ASR()
    for j in range(3, 6):
        d = subprocess.check_output(
            [
                "bin/ffmpeg",
                "-loglevel",
                "error",
                "-i",
                f"state/{j}.wav",
                "-ar",
                "16000",
                "-f",
                "s16le",
                "pipe:1",
            ]
        )
        print(j, classify(a.run(d)))
