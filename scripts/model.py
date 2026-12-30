"""Fetch only the pinned ONNX weights and tokenizer, never model repository code."""

from pathlib import Path
import urllib.request
import hashlib
import tempfile


def digest(name, content):
    if name.endswith(".onnx"):
        return hashlib.sha256(content).hexdigest()
    return hashlib.sha1(
        b"blob " + str(len(content)).encode() + b"\0" + content
    ).hexdigest()


BASE = "https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-2-v2/resolve/1b5cd67b15209f24824c50370e0397743aa9b787/"
root = Path(__file__).resolve().parents[1] / ".data" / "reranker"
root.mkdir(exist_ok=True, parents=True)
for name, size, expected in [
    ("tokenizer.json", 711396, "688882a79f44442ddc1f60d70334a7ff5df0fb47"),
    (
        "onnx/model_quint8_avx2.onnx",
        15794398,
        "2c7f4c682cf9320acb3748c619b2e21d24ef460e2f96b98b0ab6b190c5eb2ca9",
    ),
]:
    target = root / Path(name).name
    if (
        target.is_file()
        and target.stat().st_size == size
        and digest(name, target.read_bytes()) == expected
    ):
        print("Verified cached", name)
        continue
    with urllib.request.urlopen(BASE + name, timeout=90) as response:
        content = response.read(size + 1)
    if len(content) != size or digest(name, content) != expected:
        raise ValueError("Invalid download: " + name)
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as temp:
        temp.write(content)
    Path(temp.name).replace(target)
    print("Verified", name)
