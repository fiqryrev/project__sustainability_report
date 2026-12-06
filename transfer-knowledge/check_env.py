"""Check that the ML environment works and which accelerator PyTorch can use.

Run from the repo root:  python transfer-knowledge/check_env.py
"""
import importlib
import platform
import sys

print(f"Python {sys.version.split()[0]} on {platform.system()} {platform.machine()}")

missing = []
for mod in ["torch", "transformers", "sentence_transformers", "setfit", "datasets", "sklearn", "pandas", "numpy"]:
    try:
        m = importlib.import_module(mod)
        print(f"  ok  {mod:22s} {getattr(m, '__version__', '?')}")
    except ImportError:
        missing.append(mod)
        print(f"  --  {mod:22s} MISSING")

if "torch" not in missing:
    import torch

    hip = getattr(torch.version, "hip", None)
    if torch.cuda.is_available():
        backend = "ROCm (AMD GPU)" if hip else "CUDA (NVIDIA GPU)"
        print(f"\nAccelerator: {backend} -> {torch.cuda.get_device_name(0)}")
        print("Notebook DEVICE will be 'cuda' (ROCm also reports as cuda). SetFit and fine-tuning are fine here.")
    elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        print("\nAccelerator: Apple MPS")
    else:
        print("\nAccelerator: none, CPU only.")
        print("Sections 1 to 6 and 9 (fast models) run fine on CPU.")
        print("SetFit and fine-tuning will be slow: use Google Colab (T4) for those, or set RUN_SETFIT/RUN_FINETUNE = False.")
    x = torch.randn(256, 256)
    print("Tensor smoke test:", float((x @ x).sum()) != 0.0)

if missing:
    print("\nInstall the missing packages: see transfer-knowledge/README.md step 3.")
    sys.exit(1)
print("\nEnvironment OK.")
