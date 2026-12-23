"""Inspect the encoded artifact, including actual decoded pixels and sound."""
import json,os,re,subprocess
from pathlib import Path
import numpy as np
import imageio_ffmpeg
from backend.core import ROOT
def review(movie,q,p,c):
    probe=c.get('FFPROBE') or str(ROOT/'node_modules/@remotion/compositor-win32-x64-msvc/ffprobe.exe')
    if not Path(probe).is_file() and not c.get('FFPROBE'):probe='ffprobe'
    ff=c.get('FFMPEG') or imageio_ffmpeg.get_ffmpeg_exe()
    def read(args):return subprocess.check_output(args+[str(movie)] if args[0]==probe else args,timeout=110,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    streams=json.loads(read([probe,'-v','error','-show_streams','-of','json']))['streams']
    video=next(s for s in streams if s['codec_type']=='video')
    sound=next((s for s in streams if s['codec_type']=='audio'),None)
    d=q['seconds'];frames=int(video['nb_frames'])
    if (video['width'],video['height'],video['pix_fmt'],video['codec_name'],frames)!=(1920,1080,'yuv420p','h264',q['fps']*d) or abs(float(video['duration'])-d)>.04:raise ValueError("帧数、尺寸、编码或时长不符")
    if q['music'] and (not sound or sound['codec_name']!='aac' or sound['channels']!=2 or abs(float(sound['duration'])-d)>.07):raise ValueError("声音轨道错误")
    if sound and not q['music']:raise ValueError("静音片出现音轨")
    rs=read([ff,'-v','error','-i',str(movie),'-vf','fps=6,scale=192:108','-pix_fmt','gray','-f','rawvideo','-'])
    img=np.frombuffer(rs,'uint8').reshape(-1,108,192).astype('float32')
    diff=np.abs(np.diff(img,axis=0)).mean((1,2))
    blank=img.std((1,2))<1.8
    if np.convolve(blank,np.ones(4),mode='valid').max()>=4:raise ValueError('连续空白画面超过半秒')
    issues=[];scenes=[]
    for i,s in enumerate(p['shots']):
        region=diff[int(s['start']*6):max(int(s['start']*6)+1,int(s['end']*6)-1)]
        val=float(np.mean(region<.52))
        if val>.79:issues.append(f'第 {i+1} 镜大部分时间静止，建议缩短')
        scenes.append(dict(shot=i+1,median=round(float(np.median(region)),2),still=round(val,2)))
    audio={}
    if sound:
        a=np.frombuffer(read([ff,'-v','error','-i',str(movie),'-vn','-ac','2','-ar','48000','-f','f32le','-']),'<f4').reshape(-1,2)
        rms=20*np.log10(np.mean(a*a)**.5+1e-8);peak=20*np.log10(np.max(np.abs(a))+1e-8)
        if rms<-50:raise ValueError('导出音轨接近无声')
        if peak>-.1 or rms<-25:issues.append('建议复听音量和峰值')
        onsets=[]
        env=np.mean(np.abs(a[:len(a)//480*480].reshape(-1,480,2)),axis=(1,2))
        for event in p.get('events',[]):
            x=round(event['time']*100)
            segment=env[max(0,x-7):x+9]
            onsets.append(round(float(max(segment)/(np.median(segment)+1e-7)),2))
        audio=dict(rmsDB=round(float(rms),2),peakDB=round(float(peak),2),events=len(onsets),localPeakRatios=onsets)
    return dict(width=1920,height=1080,frames=frames,seconds=d,codec='h264',audio='aac' if sound else 'silent',audioAnalysis=audio,scenes=scenes,frameSamples=len(img),concerns=issues)

