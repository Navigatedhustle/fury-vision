"""Synthesize stock English check-in prompts offline with Kokoro 0.19."""

import subprocess, wave
from pathlib import Path
import numpy as np
import onnxruntime as rt
from speech import prompts, ASR, classify

# Fixed US English pronunciation guide for prompts and the separate response fixtures.
phones = [
    "aɪ nˈoʊtɪst ə pˈɑːsəbəl fˈɔːl. kæn juː tˈɛl miː wʌt hˈæpənd?",
    "duː juː nˈiːd hˈɛlp? plˈiːz sˈeɪ jˈɛs ɔːɹ nˈoʊ.",
    "aɪv flˈæɡd ðɪs fɔːɹ ɹɪvjˈuː. ðɪs ɪz ə dˈɛmoʊ. noʊ kˈɔːl wəz mˈeɪd.",
    "jˈɛs, aɪ nˈiːd hˈɛlp.",
    "aɪm oʊkˈeɪ.",
    "aɪm nˈɑːt oʊkˈeɪ.",
    "aɪ hˈɜːd juː. aɪv flˈæɡd ðɪs fɔːɹ ɹɪvjˈuː. noʊ kˈɔːl wəz mˈeɪd.",
    "θˈæŋk juː fɔːɹ lˈɛtɪŋ miː nˈoʊ.",
    "aɪ tɹˈɪpt ænd fˈɛl. maɪ hˈɪp hˈɜːts.",
]


def generate():
    root = Path("models/kokoro-en-v0_19")
    options = rt.SessionOptions()
    options.intra_op_num_threads = 4
    tts = rt.InferenceSession(
        str(root / "model.onnx"),
        sess_options=options,
        providers=["CPUExecutionProvider"],
    )
    vocab = {s[0]: int(s[2:]) for s in (root / "tokens.txt").read_text().splitlines()}
    voices = np.fromfile(root / "voices.bin", dtype="f").reshape(11, 511, 256)
    asr = ASR()
    for i, phrase in enumerate(phones):
        ids = [vocab[ch] for ch in phrase]
        style = voices[6 if i in (3, 4, 5, 8) else 0, len(ids) - 1][None, :]
        a = tts.run(
            None,
            dict(
                tokens=np.array([[0, *ids, 0]], np.int64),
                style=style,
                speed=np.array([1.03], np.float32),
            ),
        )[0].flatten()
        # Trim long synthesized pauses while retaining a natural tail.
        active = np.flatnonzero(np.abs(a) > 0.008)
        a = a[max(0, active[0]-1400):active[-1]+3000]
        samples = (a / max(0.001, max(abs(a))) * 27000).astype("<i2")
        name = f"state/care-{i}.wav"
        with wave.open(name, "wb") as w:
            w.setparams((1, 2, 24000, 0, "NONE", ""))
            w.writeframes(samples.tobytes())
        data = subprocess.check_output(
            [
                "bin/ffmpeg",
                "-v",
                "error",
                "-i",
                name,
                "-ar",
                "16000",
                "-f",
                "s16le",
                "-",
            ]
        )
        result = asr.run(data)
        print(
            "prompt",
            i,
            round(len(samples) / 24000, 2),
            classify(result),
            len(result),
            flush=True,
        )
        if i in (3, 4, 5):
            assert classify(result) == ("Reports okay" if i == 4 else "Help requested")


if __name__ == "__main__":
    generate()
