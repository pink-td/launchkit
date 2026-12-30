"""Local soundtrack comparisons. Review files never replace the approved movie."""
import subprocess

from audit import check_delivery
from record import FF
from source import sha


def alternative(root, audit):
    selected = audit.get("media",{}).get("master")
    for old,new in (("A","B"),("B","A")):
        source = root / ("master"+old+".wav")
        target = root / ("master"+new+".wav")
        if selected and source.is_file() and target.is_file() and sha(source)==selected:
            if sha(target)!=selected:
                return new
    return None


def video_hash(movie):
    return subprocess.check_output([FF,"-nostdin","-v","error","-xerror","-i",str(movie),
        "-map","0:v:0","-c:v","copy","-f","hash","-"],timeout=120)


def compare(root, audit, tag, folder):
    if tag not in ("A","B") or tag!=alternative(root,audit):
        raise ValueError("missing alternate soundtrack")
    source = root/"spot.mp4"
    if sha(source)!=audit["sha"]:
        raise ValueError("source changed")
    master = root/("master"+tag+".wav")
    folder.mkdir(parents=True,exist_ok=False)
    target = folder/"comparison.mp4"
    subprocess.run([FF,"-nostdin","-v","error","-xerror","-i",str(source),"-i",str(master),
        "-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","256k",
        "-movflags","+faststart",str(target)],check=True,timeout=180)
    metrics = check_delivery(target,master,audit["media"]["frames"])
    if video_hash(source)!=video_hash(target) or sha(source)!=audit["sha"]:
        raise ValueError("picture changed")
    return dict(sha=sha(target),source=audit["sha"],master=metrics["master"],tag=tag,
                frames=metrics["frames"],diagnostic=True,humanApproved=False)
