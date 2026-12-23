#version 330
in vec2 uv; out vec4 color;
uniform sampler2D page;
uniform vec3 tintA,tintB;
uniform vec4 framing,roi;
uniform vec4 tilt;
uniform vec4 params,subject;
uniform vec2 anchor;
uniform int stageID;
uniform vec2 bottomEdge;
float sat(float x){return clamp(x,0.,1.);}
float g(float x){return exp(-x*x);}
float box(vec2 pos,vec2 halfSize,float r){
 vec2 q=abs(pos)-halfSize+r;
 return length(max(q,0.))+min(max(q.x,q.y),0.)-r;
}
float noise(vec2 n){return fract(52.982*fract(dot(n,vec2(.06711,.005837))));}
vec3 sky(vec2 p,float t,float pulse){
 vec2 q=(p-.5)*vec2(1.7778,1.);
 float w=.32*sin(t*.39)+.17;
 mat2 spin=mat2(cos(w),sin(w),-sin(w),cos(w));
 vec2 v=spin*q;
 float a=.5+.5*sin(.34*t+v.x*2.4+v.y);
 vec3 dye=mix(tintA,tintB,a);
 vec3 dark=vec3(.014,.017,.032);
 float haze=g(length(q-vec2(.65*sin(.5*t),.4*cos(.7*t)))*1.6);
 float stripe=v.y+.16*cos(2.7*v.x+.68*t)+.3*v.x-.2*sin(t*.55);
 vec3 c=dark;
 if(stageID==1){
   float z=length(v+vec2(.4*cos(.43*t),.35*sin(.56*t)))+.1*sin(5.*stripe+t);
   c+=.32*dye*g((z-.42)*2.)+.24*tintA*g((z-.71)*7.)+.22*tintB*g((z-.95)*7.);
   c+=.18*g((z-.78)*45.)+.071*g((z-.73)*78.);
 }else if(stageID==2){
   vec2 r=v-vec2(.4*sin(.32*t),.24*cos(.7*t));
   float k=atan(r.y,r.x)+t*.28;
   c=mix(vec3(.075,.032,.097),tintA,.37+.24*cos(k*3.+length(r)*3.));
   c=mix(c,tintB,.54*g((stripe-.28)*3.)+.23*haze);
   c+=.22*g((stripe-.17)*7.);
 }else if(stageID==3){
   float z=v.x+.6*v.y+.1*t+.22*stripe;
   float f=fract(6.*z);
   c+=dye*(.18+.26*haze+.23*f*f*f+.10*g((f-.96)*25.));
   c+=.04*g((f-.92)*14.)+.11*g((z-1.)*4.);
 }else{
   c+=tintA*(.46*g((stripe-.32)*3.5)+.15*haze);
   c+=tintB*(.34*g((stripe+.28)*4.)+.19*g((stripe+.25)*55.));
   c+=.12*g((stripe-.19)*13.);
 }
 float wake=stripe+.07*sin(5.*v.x-.65*t)+.16*pulse;
 vec3 light=mix(tintB,tintA,.5+.5*cos(3.*wake+t));
 c+=light*(.085*g((wake+.34)*10.)+.033*g((wake+.29)*65.))*(.6+pulse);
 return c*(1.-.16*dot(q,q))+.095*pulse*dye;
}
void main(){
 vec2 px=gl_FragCoord.xy;
 vec2 p=px/vec2(1920.,1080.);
 float t=params.x,pulse=params.y,layer=params.z,fade=params.w;
 vec3 backdrop=sky(p,t,pulse);
 vec2 screen=framing.zw;
 vec2 dv=(px-framing.xy)/screen;
 float s=sin(tilt.x),c=cos(tilt.x);
 dv=mat2(c,-s,s,c)*dv;
 dv/=max(.6,1.+dv.x*tilt.y+dv.y*tilt.z);
 vec2 pos=dv+.5;
 vec2 crop=vec2(.5,.5*(bottomEdge.y-bottomEdge.x));
 vec2 midpoint=crop+vec2(0.,bottomEdge.x);
 float dist=box((pos-midpoint)*screen,screen*crop,clamp(screen.x*.018,10.,42.));
 vec2 disp=pos*screen;
 float drop=box((pos-midpoint)*screen-vec2(17,49),screen*crop,40.);
 vec3 ink=backdrop*(1.-.66*exp(-max(0.,drop)/52.));
 vec3 base=texture(page,pos).rgb;
 vec2 halfSize=max(vec2(8.),roi.zw*screen*.5);
 vec2 d=(pos-roi.xy)*screen;
 float corner=min(22.,min(halfSize.x,halfSize.y)*.17);
 float focus=box(d,halfSize,corner);
 float gloss=g(dot(p,vec2(.84,.32))*4.-1.1-tilt.w*4.);
 float shadow=exp(-max(0.,box(d-vec2(5.,24.),halfSize,corner))/31.);
 vec3 blur=textureLod(page,pos,2.8).rgb;
 float radius=length((pos-subject.xy)*screen/vec2(1200.,910.));
 float falloff=smoothstep(.13,.85,radius);
 float dof=falloff*(.48*subject.z+.33*subject.w);
 vec3 paper=mix(base,blur,min(.81,.31*layer+dof))*(1.-.23*layer-.075*dof);
 paper*=1.-.275*shadow*layer;
 paper+=.037*gloss;
 float height=1.+.108*layer;
 vec2 cut=(d+vec2(0.,10.*layer))/height;
 float f=box(cut,halfSize,corner);
 vec3 surface=texture(page,roi.xy+cut/screen).rgb;
 paper=mix(paper,surface,layer*(1.-smoothstep(-1.3,1.3,f)));
 paper+=layer*g((f+1.)*.5)*(.32+.39*tintA);
 float aa=1.-smoothstep(-1.,1.,dist);
 vec3 outc=mix(ink,paper,aa);
 outc+=.32*g(dist*.76);
 outc=mix(backdrop,outc,fade);
 outc+=.005*(noise(px)-.5);
 color=vec4(outc,1.);
}