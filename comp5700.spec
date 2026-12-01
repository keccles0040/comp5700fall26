# PyInstaller spec for the COMP 5700 project binary.
# Build from an activated virtual environment with:  pyinstaller comp5700.spec
from PyInstaller.utils.hooks import collect_all, copy_metadata

datas, binaries, hiddenimports = [], [], []
for package in ("transformers", "tokenizers", "safetensors", "accelerate", "huggingface_hub", "kernels"):
    try:
        d, b, h = collect_all(package)
    except Exception:  # optional package not installed
        continue
    datas += d
    binaries += b
    hiddenimports += h

# transformers checks installed package versions at import time.
for dist in ("torch", "transformers", "tokenizers", "safetensors", "accelerate",
             "huggingface_hub", "kernels", "numpy", "packaging", "filelock", "pyyaml",
             "regex", "requests", "httpx", "tqdm", "pypdf"):
    try:
        datas += copy_metadata(dist)
    except Exception:  # not installed for this transformers version
        pass

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports + ["src.extractor", "src.comparator"],
    excludes=["tensorflow", "jax", "flax", "matplotlib", "tkinter", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="comp5700", console=True)
coll = COLLECT(exe, a.binaries, a.datas, name="comp5700")
