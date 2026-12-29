"""Offline regression over explicitly supplied development archives, without running them."""
import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

import build
from showcase import candidates
from working_set import readable


def inspect(path):
    info = build.load(path.parent/"info.json")
    repo = build.safe(info["repo"])
    if build.sha(path)!=info["hash"]:
        raise ValueError("source checksum mismatch")
    options = build.frontend_options(repo,path)
    def local(name):
        return path if name==repo else build.DATA/"sources"/build.safe(name)/"HEAD"/"source.zip"
    with patch("build.pinned",side_effect=local):
        for row in options:
            if row.get("unverified"):
                continue
            _,sub,web,_ = build.clients(repo,row["module"])
            if build.module_id(dict(repo=repo,web=web,sub=sub))!=row["module"]:
                raise ValueError("wrong selected target")
    with ZipFile(path) as z:
        files = readable(z.infolist())
        pages,bundles = candidates(SimpleNamespace(z=z,files=files))
        reverse = dict(reversed(list(files.items())))
        if (pages,bundles)!=candidates(SimpleNamespace(z=z,files=reverse)):
            raise ValueError("example order depends on archive order")
        # Only copy the discovery inputs. Keep relative module paths and dependency names.
        with TemporaryDirectory() as directory:
            alias = repo.partition("/")[0]+"/anonymous-fixture"
            other = Path(directory)/"source.zip"
            with ZipFile(other,"w") as target:
                for entry in reversed(z.infolist()):
                    _,_,name = entry.filename.partition("/")
                    if (name.endswith("package.json") and entry.file_size<=1000000
                            or "/" not in name and name.lower().startswith("readme")
                            and entry.file_size<=2000000):
                        data = z.read(entry)
                        if "/" not in name and name.lower().startswith("readme"):
                            data = re.sub(rb"/"+re.escape(repo.encode())+rb"(?=(?:[.]git)?(?:[^\w.-]|$))",
                                          b"/"+alias.encode(),data)
                        target.writestr("renamed/"+name,data)
            build.save(other.parent/"info.json",dict(repo=alias,hash=build.sha(other)))
            if build.frontend_options(alias,other)!=options:
                raise ValueError("candidate list changed after rename or reordering")
    return dict(repo=repo,source=info["hash"],pages=len(pages),bundles=len(bundles),
                verified=[r["module"] for r in options if not r.get("unverified")])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives",nargs="+",type=Path)
    results = [inspect(path) for path in parser.parse_args().archives]
    print(json.dumps(results,ensure_ascii=False,indent=2))
