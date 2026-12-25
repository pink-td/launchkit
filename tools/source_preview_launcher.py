"""Start a checked source-only LaunchKit instance, with existing read-only dependencies."""
import argparse
from pathlib import Path
import os
import re
import runpy
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.source_preview_dependencies import PORT, dependency_path, profile, runtime_path
from tools.process_temp import process_temp
from tools.stage_launchkit_source_preview import verify_staged_source


def scene(*,check_only):
    source=profile(ROOT)
    if source is None:raise ValueError("This starter needs an isolated source preview")
    verify_staged_source(ROOT,source)
    runtime=runtime_path(ROOT)
    for mod in ("uvicorn","fastapi","pydantic","dotenv","playwright"):
        dependency_path(ROOT,".runtime",mod,directory=True)
    images=dependency_path(ROOT,".runtime","imageio_ffmpeg","binaries",directory=True)
    choices=sorted(images.glob("*.exe"))
    if len(choices)!=1:raise ValueError("Expected one approved local encoder")
    ffmpeg=dependency_path(ROOT,".runtime","imageio_ffmpeg","binaries",choices[0].name)
    ffprobe=dependency_path(ROOT,"node_modules","@remotion","compositor-win32-x64-msvc","ffprobe.exe")
    from tools.pinned_node_runtime import LEGACY_POSIX, select
    # The only fallback is the same already-pinned installed Node used by the review copy.
    if select(ROOT,legacy=Path(LEGACY_POSIX)) is None:raise ValueError("Checked local parser unavailable")
    temp=process_temp(create=not check_only)
    return source,runtime,temp,ffmpeg,ffprobe


def start(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    choice=p.add_mutually_exclusive_group()
    choice.add_argument("--paths",action="store_true")
    choice.add_argument("--server",action="store_true")
    choice.add_argument("--stop",action="store_true")
    p.add_argument("--stage-name")
    p.add_argument("--commit")
    a=p.parse_args(argv)
    if a.stage_name or a.commit:
        # Called by the top-level double-click entry. Verify before executing
        # the stage's copy of this starter; a changed stage script is not trusted.
        try:
            if (not a.stage_name or not a.commit or not re.fullmatch(r"[0-9a-f]{40}",a.commit) or
                not re.fullmatch(r"source-"+a.commit[:12]+r"-[0-9a-f]{8}",a.stage_name) or profile(ROOT) is not None):
                raise ValueError()
            dest=ROOT/"workbench"/"release-builds"/a.stage_name
            source=profile(dest)
            if source is None or source.workspace!=ROOT or source.commit!=a.commit:
                raise ValueError()
            verify_staged_source(dest,source)
        except (OSError,ValueError,subprocess.SubprocessError):
            print("The verified LaunchKit source preview is missing or was changed.",file=sys.stderr)
            return 2
        forwarded=["--paths"] if a.paths else ["--server"] if a.server else ["--stop"] if a.stop else []
        return subprocess.run([sys.executable,"-ISB",str(dest/"tools"/"source_preview_launcher.py"),*forwarded],
                              cwd=dest,check=False).returncode
    try:
        source,runtime,tmp,ffmpeg,ffprobe=scene(check_only=a.paths)
    except (OSError,ValueError,subprocess.SubprocessError):
        print("This source preview could not verify the existing local dependencies or its private workspace.",file=sys.stderr)
        return 2
    if a.paths:
        import json
        print(json.dumps(dict(commit=source.commit,port=PORT,sourceRoot=str(ROOT),
                              dataRoot=str(ROOT/"workbench"),processTemp=str(tmp),
                              dependencyRoot=str(source.workspace),downloadsRequiredForStartup=False),ensure_ascii=True))
        return 0
    # Keep only what the OS and already-installed browser driver need. There
    # is no provider key, global proxy, npm cache or user config in this app.
    allow={"SYSTEMROOT","WINDIR","PROGRAMFILES","PROGRAMFILES(X86)","PROGRAMW6432",
          "COMSPEC","PATHEXT","NUMBER_OF_PROCESSORS","OS","PROCESSOR_ARCHITECTURE"}
    inherited={k:v for k,v in os.environ.items() if k.upper() in allow}
    os.environ.clear()
    os.environ.update(inherited)
    when=str(tmp)
    os.environ.update(TEMP=when,TMP=when,TMPDIR=when,USERPROFILE=when,LOCALAPPDATA=when,APPDATA=when,
        PYTHONDONTWRITEBYTECODE="1",PYTHONUTF8="1",PYTHONPATH=os.pathsep.join((str(ROOT),str(runtime))),
        OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1",
        FFMPEG=str(ffmpeg),FFPROBE=str(ffprobe),LK_DOT_BRANCH="1",LK_HOME=str(ROOT),LK_NODE_ROOT=str(source.workspace))
    sys.dont_write_bytecode=True
    sys.path[:0]=[str(ROOT),str(runtime)]
    os.chdir(ROOT)
    sys.argv=[str(ROOT/"backend"/"__main__.py")]+(["--stop"] if a.stop else [] if a.server else ["--open"])
    runpy.run_module("backend",run_name="__main__",alter_sys=True)
    return 0


if __name__=="__main__":
    raise SystemExit(start())
