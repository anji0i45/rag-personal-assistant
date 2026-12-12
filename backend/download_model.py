from pathlib import Path
import subprocess

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
ROOT = Path(__file__).resolve().parent.parent / "data" / "minilm" / REVISION


def download():
    ROOT.mkdir(parents=True, exist_ok=True)
    for filename in ("tokenizer.json", "onnx/model.onnx"):
        target = ROOT / Path(filename).name
        url = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{REVISION}/{filename}"
        temp = target.with_suffix(".part")
        subprocess.run(["curl", "-fsSL", "--retry", "2", "-o", str(temp), url], check=True)
        temp.replace(target)


if __name__ == "__main__":
    download()
