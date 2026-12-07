# PyInstaller build: python -m PyInstaller installer/pce.spec  (run on Windows, from the repo root)
# Produces dist/PriceChangeExplainer/ with the Python runtime and every library inside.
# Contains NO .env, key, logs, tests or company data - only the small sample_data.
import os
ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "src", "launcher.py")],
    pathex=[os.path.join(ROOT, "src")],
    datas=[
        (os.path.join(ROOT, "src", "web"), "web"),
        (os.path.join(ROOT, "prompts"), "prompts"),
        (os.path.join(ROOT, "sample_data", "exports"), os.path.join("sample_data", "exports")),
        (os.path.join(ROOT, "sample_data", "company_files"), os.path.join("sample_data", "company_files")),
    ],
    hiddenimports=["app", "uvicorn.logging", "uvicorn.loops.auto", "uvicorn.protocols.http.auto",
                   "uvicorn.protocols.websockets.auto", "uvicorn.lifespan.on"],
    excludes=["tkinter", "pytest", "matplotlib", "numpy", "pandas"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="PriceChangeExplainer",
          console=True)  # the console window is the 'launcher window': closing it stops the system
coll = COLLECT(exe, a.binaries, a.datas, name="PriceChangeExplainer")
