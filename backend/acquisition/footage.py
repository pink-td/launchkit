"""Keep timing and real pixels from repository demonstrations, with bounded work."""
import io,zipfile
from pathlib import Path
from PIL import Image

def retain(source,entry,folder):
    if source.format not in ('GIF','WEBP','PNG') or not getattr(source,'is_animated',False):return
    w,h=source.size
    if w*h>4600000:return
    source.seek(0)
    times=[];duration=0.;count=0
    path=Path(folder)/(Path(entry['name']).stem+'.clip')
    with zipfile.ZipFile(path,'w',zipfile.ZIP_STORED) as z:
        for i in range(min(360,245000000//max(w*h,1))):
            if duration>24 or count>24500000:break
            try:source.seek(i)
            except EOFError:break
            if not times or duration-times[-1]>=.061:
                im=source.convert('RGB')
                im.thumbnail((1728,1176),Image.Resampling.LANCZOS)
                buf=io.BytesIO()
                im.save(buf,'JPEG',quality=91,subsampling=0)
                data=buf.getvalue()
                z.writestr(str(len(times))+'.jpg',data)
                count+=len(data)
                times.append(round(duration,3))
            duration+=min(3.,max(.018,float(source.info.get('duration',90) or 90)*.001))
    if len(times)>=3:entry['footage']=dict(times=times,duration=round(duration,3))
    else:path.unlink(missing_ok=True)

