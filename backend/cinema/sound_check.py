"""Technical QC of the *decoded release AAC*, not a judgement of a music arrangement."""
import json,math,subprocess
import numpy as np

def summarize(measurement,pcm,duration,rate=16000):
    if len(pcm)%2 or not 0<duration<=30 or abs(len(pcm)/(2*rate)-duration)>.16:raise ValueError('Decoded soundtrack duration mismatch')
    try:level,peak,lra=[float(measurement[k]) for k in ('input_i','input_tp','input_lra')]
    except (KeyError,ValueError,TypeError):raise ValueError('No loudness measurement') from None
    if not all(math.isfinite(x) for x in (level,peak,lra)) or not(-24<=level<=-9 and -16<=peak<=-.4 and 0<=lra<=17):
        raise ValueError('Encoded soundtrack outside product playback limits')
    values=np.frombuffer(pcm,dtype='<i2').astype(np.float64)/32768
    size=max(1,rate//4);windows=[values[k:k+size] for k in range(0,len(values)-size+1,size)]
    envelopes=[20*math.log10(max(1e-8,float(np.sqrt(np.mean(w*w))))) for w in windows]
    longest=run=0
    for loud in envelopes[2:-2]:
        run=run+1 if loud<-64 else 0;longest=max(longest,run)
    if not envelopes or longest>=4:raise ValueError('Unexpected sustained silence inside original score')
    return dict(source='decoded-delivery-AAC',integratedLUFS=level,truePeakDBTP=peak,loudnessRangeLU=lra,
                longestInternalSilenceSeconds=round(longest*.25,2),windowSeconds=.25,decodedSeconds=round(len(values)/rate,3),
                method='FFmpeg loudnorm input measurement + decoded 16kHz PCM quarter-second RMS',
                technicalOnly=True,humanMusicalReviewRequired=True)

def verify_audio(ff,path,duration):
    if path.name!='film.mp4' or not path.is_file():raise ValueError('Missing release film for audio QC')
    opts=[ff,'-nostdin','-hide_banner','-i',str(path),'-map','0:a:0','-vn','-sn','-dn']
    q=subprocess.run(opts+['-af','loudnorm=I=-16:TP=-1:LRA=11:print_format=json','-f','null','-'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=25)
    if q.returncode or len(q.stderr)>500000:raise ValueError('Decoded AAC loudness meter failed')
    text=q.stderr.decode('utf8','replace');l=text.rfind('{');r=text.rfind('}')
    if not 0<=l<r:raise ValueError('Invalid AAC loudness readout')
    m=json.loads(text[l:r+1])
    proc=subprocess.run(opts+['-loglevel','error','-ac','1','-ar','16000','-f','s16le','pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=20)
    if proc.returncode or len(proc.stdout)>1000000:raise ValueError('Audio QC decoding budget exceeded')
    return summarize(m,proc.stdout,duration)
