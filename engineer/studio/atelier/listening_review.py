"""Build a local anonymous comparison from existing, independently levelled prints."""
import json
from pathlib import Path
import secrets
import shutil
import subprocess

from projector import FF
from source import load, save, sha


def validate(root):
    data = load(root / "listen.json")
    streams = set()
    levels = []
    if len(data) != 2:
        raise ValueError("need two versions")
    for name, row in data.items():
        if Path(name).name != name or name in (".",".."):
            raise ValueError("invalid revision")
        movie = root / name / "listen.mp4"
        if not movie.resolve().is_relative_to(root.resolve()) or sha(movie) != row["file"]:
            raise ValueError("modified print")
        streams.add(subprocess.check_output([FF, "-v", "error", "-i", str(movie),
                    "-map", "0:v:0", "-c:v", "copy", "-f", "hash", "-"]))
        report = subprocess.run([FF, "-hide_banner", "-i", str(movie), "-vn", "-af",
                    "ebur128=peak=true", "-f", "null", "-"], capture_output=True, check=True)
        import re
        summary = report.stderr.decode("utf8","replace").split("Summary:")[-1]
        loudness, peak = [float(re.search(k+r"\s+(-?\d+\.\d+)", summary)[1])
                          for k in ("I:", "Peak:")]
        if [loudness, peak] != row["levels"] or peak >= 0:
            raise ValueError("level record mismatch or clipping")
        levels.append(loudness)
    if len(streams) != 1 or abs(levels[0]-levels[1]) > .2:
        raise ValueError("picture or listening level changed")
    return data


def validate_camera(root):
    from camera_review import compare
    from hub import digest
    versions = load(root/"check.json")
    if set(versions)!={"locked","advance"}:
        raise ValueError("need a fixed and a single-push print")
    traces, sound, frames = {}, set(), set()
    result = {}
    for name,row in versions.items():
        movie=root/(name+".mp4")
        key=row["trace"]
        if len(key)!=64 or any(c not in "0123456789abcdef" for c in key):
            raise ValueError("bad render reference")
        path=root/"cache"/(key+".json")
        if not all(p.resolve().is_relative_to(root.resolve()) for p in (movie,path)):
            raise ValueError("media outside project")
        info=load(path)
        logs=info["frames"]
        if not logs or sha(movie)!=row["sha"] or digest(logs)!=info["logHash"]:
            raise ValueError("camera print or trace changed")
        traces[name]=logs
        def fingerprint(path,stream):
            return subprocess.check_output([FF,"-nostdin","-v","error","-xerror","-i",str(path),
                         "-map",stream,"-c","rawvideo" if stream=="0:v:0" else "copy","-f","hash","-"])
        sound.add(fingerprint(movie,"0:a:0"))
        original = path.with_suffix(".mp4")
        if sha(original)!=info["sha"] or fingerprint(movie,"0:v:0")!=fingerprint(original,"0:v:0"):
            raise ValueError("video differs from measured frames")
        frames.add((len(logs),info["width"]))
        result[name]=dict(file=row["sha"],path=movie)
    compare(traces["advance"],traces["locked"])
    if len(sound)!=1 or len(frames)!=1 or result["locked"]["file"]==result["advance"]["file"]:
        raise ValueError("different audio, dimensions, or identical versions")
    return result


def build(roots, out, *, camera=False):
    if not roots:
        raise ValueError("no listening pairs")
    verify = validate_camera if camera else validate
    verified = [(r,verify(r)) for r in roots]
    out.mkdir(parents=True,exist_ok=False)
    key = {}
    playlist = []
    for root,data in verified:
        group = []
        for name, row in data.items():
            token = secrets.token_hex(8)
            target = out / (token + ".mp4")
            shutil.copyfile(row["path"] if camera else root / name / "listen.mp4", target)
            if sha(target) != row["file"]:
                raise ValueError("copy mismatch")
            key[token] = dict(project=root.name,revision=name,sha=row["file"])
            group.append(token)
        secrets.SystemRandom().shuffle(group)
        playlist.append(group)
    save(out.parent / (out.name+"-key.json"), key)
    template = Path(__file__).with_name("listening_review.html").read_text("utf8")
    template = template.replace("__CAMERA__",json.dumps(camera))
    (out/"index.html").write_text(template.replace("__PAIRS__",json.dumps(playlist)), "utf8")


if __name__ == "__main__":
    import sys
    args=sys.argv[1:]
    camera=args[0]=="--camera"
    if camera:
        args=args[1:]
    build([Path(p) for p in args[1:]],Path(args[0]),camera=camera)
