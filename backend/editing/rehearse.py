"""Inspect actual GPU frames before encoding. Tune only measured visual defects."""
import numpy as np
from PIL import Image

def rehearse(projector,fb):
    metrics=[]
    def sample(shot):
        frames=[]
        for u in (.17,.32,.47,.62,.77,.88):
            projector.frame(shot['start']+(shot['end']-shot['start'])*u)
            rgb=Image.frombytes('RGB',(1920,1080),fb.read(components=3,alignment=1))
            frames.append(np.asarray(rgb.resize((192,108),Image.Resampling.BOX).convert('L'),dtype='float32'))
        pixels=np.stack(frames)
        # Penalise still text and gradient-only motion separately.
        detail=pixels[:,1:,1:]-(pixels[:,:-1,1:]+pixels[:,1:,:-1])*.5
        edges=np.abs(detail)>16
        change=np.abs(np.diff(pixels,axis=0))
        return dict(contrast=round(float(np.median(pixels.std(axis=(1,2)))),2),
                    detail=round(float(np.median(edges.mean(axis=(1,2)))),5),
                    movement=round(float(np.median(change.mean(axis=(1,2)))),3),
                    movingArea=round(float(np.median((change>17).mean(axis=(1,2)))),4))
    for i,shot in enumerate(projector.shots):
        quality=sample(shot);adjust=[];initial=dict(quality)
        if shot['device'] not in ('scan','seal'):
            k=str(i)
            if quality['movement']<4.6 or quality['movingArea']<.038:
                projector.motion[k]=.071
                adjust.append('camera')
            if quality['contrast']<20 and quality['detail']<.025:
                style=projector.rows[i]['style']
                # Do not override a colored stage with unknown brightness.
                if style!='color':
                    projector.strength[k]='0a0b10' if style in ('light','milk') else 'ffffff'
                    adjust.append('contrast')
            if adjust:
                quality=sample(shot)
                if quality['movement']<initial['movement'] and quality['contrast']<=initial['contrast']:
                    quality=initial;adjust=[];projector.strength.pop(k,None);projector.motion.pop(k,None)
        metrics.append(dict(shot=i+1,initial=initial,changes=adjust,final=quality))
    return dict(samplesPerShot=6,metrics=metrics,pace=projector.motion,exposure=projector.strength)

