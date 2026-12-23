"""Animated transcript of a successful isolated program. Never treat the transcript as a GUI recording."""
from pathlib import Path
import io,zipfile,hashlib,re,os
from PIL import Image,ImageDraw,ImageFont
from backend.acquisition.container import cli,available
from backend.core import save,Cancelled
from .environment import update
from .camera import thumb,delta

def transcript(command,output,index,run):
    command=' '.join(command.split())
    output=re.sub(r'\x1b\[[\d;]*m','',output.expandtabs(4)).strip()
    if not command or not output or re.search(r'[\x00-\x08\x0b-\x1f]',output) or len(command)>145:
        raise ValueError('终端输出不可读')
    if output.lower().startswith(('usage:','traceback ','error:','help:')):raise ValueError('仅有帮助或报错')
    # Display actual captured stdout preserving its line order and spacing.
    fonts=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
    font=ImageFont.truetype(str(fonts/('consola.ttf' if (command+output).isascii() else 'msyh.ttc')),35)
    def lines(s):
        rows=[]
        for line in s.splitlines() or ['']:
            row=''
            for ch in line:
                if font.getlength(row+ch)>1390:rows.append(row);row=''
                row+=ch
            rows.append(row)
        return rows
    cmd=lines('> '+command);stdout=lines(output)
    if len(stdout)+len(cmd)>15:raise ValueError('示例输出无法完整呈现，请换用短例子')
    def snap(typed,returned):
        frame=Image.new('RGB',(1600,1000),'#10131c');g=ImageDraw.Draw(frame)
        for i,c in enumerate(('#f2766e','#fac86f','#70d89f')):g.ellipse((44+38*i,40,64+38*i,60),fill=c)
        g.line((0,99,1600,99),fill='#343b45',width=2)
        y=max(150,496-26*(len(cmd)+len(stdout)))
        for row in lines('> '+typed):
            g.text((81,y),row,font=font,fill='#8eeddb');y+=52
        if not returned:
            x=86+font.getlength(row);g.rectangle((x,y-45,x+15,y-10),fill='#b6dfec')
        else:
            for row in lines(returned):
                g.text((81,y+16),row,font=font,fill='#fcf5e8');y+=52
        buf=io.BytesIO();frame.save(buf,'JPEG',quality=95);return buf.getvalue()
    results=[]
    for step,content in enumerate((command,output)):
        n=min(24,max(2,len(content)))
        dst=run.path/('take%02d.clip'%(index+step))
        with zipfile.ZipFile(dst,'w') as archive:
            for i in range(n+1):
                run.check()
                portion=content[:round(i*len(content)/n)]
                frame=snap(command,portion) if step else snap(portion,'')
                if not i:first=thumb(frame)
                archive.writestr(str(i)+'.jpg',frame)
        changed,roi=delta(first,thumb(frame))
        results.append(dict(id=index+step,op='program',kind='program',label='标准输出' if step else '命令',purpose='读取程序实际输出' if step else '执行仓库示例',
            value=output[:110] if step else command,after=content,before=command if step else '',change=content[:210],file=dst.name,
            control=roi,effect=roi,point=roi[:2],pixels=changed,times=[i/n for i in range(n+1)],hash=hashlib.sha256(dst.read_bytes()).hexdigest()))
    return results

def demonstrate(run,idx,agent,wish):
    update(run,'build','查找可在隔离容器执行的官方示例')
    if not available():raise ValueError('需要预装离线 Python 镜像或补充真实终端录屏')
    from .builder import minimum
    history=[];takes=[];seen=set();errors=[]
    for _ in range((minimum(run.q['seconds'])+1)//2+1):
        run.check()
        try:
            pair=cli(run,idx,agent,history)
            history.append(pair)
            if pair['output'] in seen:continue
            sample=transcript(pair['command'],pair['output'],len(takes),run)
            if min(t['pixels'] for t in sample)<19:continue
            seen.add(pair['output']);takes.extend(sample)
            save(run.path/'takes.json',takes);save(run.path/'transcript.json',history)
            update(run,'record','已复核容器返回的终端记录',count=len(takes),frames=sum(len(t['times']) for t in takes))
            if len(takes)>=minimum(run.q['seconds']):break
        except Cancelled:raise
        except ValueError as exc:errors.append(str(exc)[:120])
    if not takes:raise ValueError('、'.join(errors[:2]) or '执行结果重复或过短')
    run.j['production']['terminal']=history
    return takes
