"""Download SadTalker checkpoints + GFPGAN enhancer weights (skip if present)."""
import os, sys, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SadTalker")
FILES = [
    ("checkpoints/mapping_00109-model.pth.tar",
     "https://github.com/OpenTalker/SadTalker/releases/download/v0.0.2-rc/mapping_00109-model.pth.tar"),
    ("checkpoints/mapping_00229-model.pth.tar",
     "https://github.com/OpenTalker/SadTalker/releases/download/v0.0.2-rc/mapping_00229-model.pth.tar"),
    ("checkpoints/SadTalker_V0.0.2_256.safetensors",
     "https://github.com/OpenTalker/SadTalker/releases/download/v0.0.2-rc/SadTalker_V0.0.2_256.safetensors"),
    ("checkpoints/SadTalker_V0.0.2_512.safetensors",
     "https://github.com/OpenTalker/SadTalker/releases/download/v0.0.2-rc/SadTalker_V0.0.2_512.safetensors"),
    ("gfpgan/weights/alignment_WFLW_4HG.pth",
     "https://github.com/xinntao/facexlib/releases/download/v0.1.0/alignment_WFLW_4HG.pth"),
    ("gfpgan/weights/detection_Resnet50_Final.pth",
     "https://github.com/xinntao/facexlib/releases/download/v0.1.0/detection_Resnet50_Final.pth"),
    ("gfpgan/weights/GFPGANv1.4.pth",
     "https://github.com/TencentARC/GFPGAN/releases/download/v1.3.0/GFPGANv1.4.pth"),
    ("gfpgan/weights/parsing_parsenet.pth",
     "https://github.com/xinntao/facexlib/releases/download/v0.2.2/parsing_parsenet.pth"),
]


def main() -> int:
    for rel, url in FILES:
        dest = os.path.join(ROOT, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if os.path.exists(dest) and os.path.getsize(dest) > 100_000:
            print(f"SKIP  {rel}  ({os.path.getsize(dest)//1024//1024} MB)", flush=True)
            continue
        print(f"GET   {rel}", flush=True)
        try:
            urllib.request.urlretrieve(url, dest + ".part")
            os.replace(dest + ".part", dest)
            print(f"OK    {rel}  ({os.path.getsize(dest)//1024//1024} MB)", flush=True)
        except Exception as exc:
            print(f"FAIL  {rel}  {exc}", flush=True)
            return 1
    print("ALL CHECKPOINTS READY", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
