"""Build a local package from the reviewed sources and selected jobs, excluding config/cache."""
from pathlib import Path
import zipfile,sys,json,re
from studio_trial import verify,ROOT
if __name__=='__main__':
    jobs=sys.argv[1:]
    for id in jobs:verify(id)
    with zipfile.ZipFile(ROOT/'checks'/'LaunchKit-Studio.zip','w',zipfile.ZIP_STORED) as z:
        for name in ['backend','frontend','tests']:
            for f in sorted((ROOT/name).rglob('*')):
                if f.is_file() and '__pycache__' not in f.parts and not f.name.startswith('.'):
                    if f.suffix not in ('.ps1','.py','.txt','.json','.frag','.glsl','.wav','.mp3','.jpg','.jsx','.tsx','.css','.html','.js','.cjs','.md'):
                        raise ValueError(f.name)
                    z.write(f,f.relative_to(ROOT))
        for name in ['tools/studio_trial.py','tools/screening.py','tools/prepare_marks.py','tools/release_studio.py','tools/build_library.py','使用说明-Studio.md','Stop-Motion.cmd']:
            z.write(ROOT/name,name)
        z.writestr('Motion.cmd',(ROOT/'Motion.cmd').read_bytes().replace(b'4326',b'4328'))
        for id in jobs:
            for f in sorted((ROOT/'library'/id).iterdir()):
                if f.is_file() and f.suffix in ('.json','.mp4','.img','.clip','.jpg','.md'):
                    z.write(f,f.relative_to(ROOT))
        print('files',len(z.namelist()),'size',sum(f.file_size for f in z.infolist()))
