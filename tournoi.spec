# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, copy_metadata
from pathlib import Path

streamlit_datas, streamlit_binaries, streamlit_hidden = collect_all("streamlit")
sortables_datas, sortables_binaries, sortables_hidden = collect_all("streamlit_sortables")
streamlit_hidden = [
    name for name in streamlit_hidden
    if not name.startswith(("streamlit.testing", "streamlit.hello"))
]

datas = streamlit_datas + sortables_datas + copy_metadata("streamlit") + copy_metadata("streamlit-sortables")
datas += [
    ("src/streamlit_app.py", "."),
    ("docs", "docs"),
    ("src/assets", "assets"),
]
datas += [(str(path), ".") for path in sorted(Path(".").glob("config_*_example.yaml"))]
project_hidden = [
    path.stem
    for path in Path("src").glob("*.py")
    if path.stem not in {"launcher"}
]
project_hidden += ["strategies", "strategies.base", "strategies.badminton", "strategies.jeux_insolites"]

a = Analysis(
    ["src/launcher.py"],
    pathex=[".", "src"],
    binaries=streamlit_binaries + sortables_binaries,
    datas=datas,
    hiddenimports=streamlit_hidden + sortables_hidden + project_hidden,
    excludes=["pyarrow", "pytest", "_pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Tournoi",
    console=True,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Tournoi",
)
