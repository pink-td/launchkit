"""A height-field material pass for agent drawn closed contours.
Only integer point data is interpreted. Lighting is calculated from local normals.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import gaussian_filter,distance_transform_edt
def emboss(layers,colors):
    size=860
    yy,xx=np.mgrid[-1:1:complex(0,size),-1:1:complex(0,size)].astype('float32')
    out=Image.new('RGBA',(size,size))
    for n,points in layers:
        poly=[(40+x*7.8,40+y*7.8) for x,y in points]
        mask=Image.new('L',(size,size))
        ImageDraw.Draw(mask).polygon(poly,fill=255)
        mask=mask.filter(ImageFilter.GaussianBlur(8))
        a=np.clip((np.asarray(mask,dtype='float32')-108)/37,0,1)
        dist=distance_transform_edt(a>.5).astype('float32')
        v=gaussian_filter(np.sqrt(np.minimum(1,dist/76))*32,4.7)
        ny,nx=np.gradient(v)
        normal=1/(1+nx*nx+ny*ny)**.5
        x=nx*normal;y=ny*normal
        col=np.array(list(bytes.fromhex(colors[n])),dtype='float32')/255
        main=np.clip(.68*normal+.53*x+.54*y,0,1)
        sheen=(.12*np.exp(-((yy+.3*xx+.34+1.22*y)**2)*13)+.8*main**26+.39*np.exp(-((yy-.6*xx+.51+x)**2)*51))
        rim=(.9*np.exp(-((dist-3)**2)/8)+.37*np.exp(-((dist-11)**2)/6))
        surface=(.59+.65*main-.2*yy)[:,:,None]*col+(rim+sheen)[:,:,None]
        shade=Image.new('RGBA',(size,size),(6,5,18))
        shade.putalpha(mask.filter(ImageFilter.GaussianBlur(17)).point(lambda x:.48*x))
        if out.getbbox():out.alpha_composite(shade,(3,17))
        img=Image.fromarray(np.clip(255*surface,0,255).astype('uint8'))
        img.putalpha(Image.fromarray((a*255).astype('uint8')))
        out.alpha_composite(img)
    return out.crop(out.getbbox()) if out.getbbox() else None

