#version 330
in vec2 uv;
out vec4 color;
uniform sampler2D art,pattern;
uniform vec4 box;
uniform float beat,alpha,white,energy,phase,exposure;
uniform int mode;
uniform vec3 tint;
float sat(float v){return clamp(v,0.,1.);}
float sq(float v){return v*v;}
float gauss(float v){return exp(-v*v);}
float noise(vec2 p){return fract(52.982*fract(dot(p,vec2(.06711056,.00583715))));}
uniform vec4 cropWindow;
uniform vec3 skyTone;
uniform int weather;
uniform vec2 drift;
// INCLUDE_SETS
void main(){
 vec2 p=(gl_FragCoord.xy-vec2(960.,540.))/1080.;
 float t=beat;
 if(mode>=30 && (uv.x>1. || uv.y>1.))discard;
 if(mode==41){
    // Focus travels through the word. Radiance is masked by the glyph.
    float d=uv.x-phase;
    float edge=.062*gauss((d+.10)*7.);
    float a=textureLod(art,uv,edge*68.).a;
    vec3 ink=mix(tint,skyTone,smoothstep(.32,.86,uv.x+.13*sin(beat*2.+uv.y*2.)));
    color=vec4(ink+.17*gauss(10.*d),a*alpha*(1.-smoothstep(.0,.23,d)));return;
 }
 if(mode==42){
    vec2 delta=(uv-cropWindow.xy)*box.zw;
    vec2 ext=max(vec2(150.,45.),cropWindow.zw*box.zw*.54);
    float d=length(delta/ext);
    float f=smoothstep(1.,2.25,d)*phase;
    vec4 pixel=textureLod(art,uv,3.35*f);
    color=vec4(pixel.rgb*(1.-.28*f),alpha*pixel.a);return;
 }
 if(mode==36){
    // Blurred continuation of the actual photographed stage.
    vec2 q=(uv-.5)*.77+.5+.047*vec2(cos(beat),sin(beat*.74));
    vec3 sum=vec3(0.);
    for(int i=0;i<12;i++){
       float a=float(i)*2.39996;
       vec2 off=.033*sqrt(float(i)+.4)*vec2(cos(a),sin(a));
       sum+=textureLod(art,q+off,5.5).rgb;
    }
    color=vec4(sum/12.,alpha);return;
 }
 if(mode==37){
    vec2 loc=(uv-cropWindow.xy)*box.zw;
    vec2 d=abs(loc)-cropWindow.zw*box.zw*.5;
    float sd=length(max(d,0.))+min(0.,max(d.x,d.y));
    float f=phase*smoothstep(8.,141.,sd);
    vec3 val=textureLod(art,uv, f*3.75).rgb*(1.-f*.36);
    float rim=exp(-abs(sd-4.)*.49)*phase*.56;
    color=vec4(val+rim*tint,alpha);return;
 }
 if(mode==38){
    vec2 q=(uv-.5)*.965+.5;
    float dist=length(uv-.5);
    vec2 v=(uv-.5)*2.;
    float vignette=1.-smoothstep(.438,.455,dist);
    vec3 col=textureLod(art,q,0.).rgb;
    col+=.42*gauss(45.*(dist-.431))+.2*gauss(9.*(v.x-.27*v.y-.17*sin(beat)));
    color=vec4(col,alpha*vignette);return;
 }
 if(mode==35){
    vec2 q=cropWindow.xy+uv*cropWindow.zw;
    float radius=min(29.,min(box.z,box.w)*.05);
    vec2 b=abs(uv-.5)*box.zw-.5*box.zw+radius;
    float sd=length(max(b,0.))+min(max(b.x,b.y),0.)-radius;
    vec3 face=texture(art,q).rgb;
    vec3 frame=mix(vec3(.6,.63,.68),vec3(.98),.5+.5*sin(uv.x*7.+uv.y*3.+beat));
    color=vec4(mix(face,frame,.83*gauss((sd+2.)/2.3)),alpha*(1.-smoothstep(-1.9,0.,sd)));return;
 }
 if(mode==30){
   vec2 l=p+drift;
   float b=t*.23; float u=sin(b+.48),v=cos(b);
   vec2 a=mat2(.86,.51,-.51,.86)*l;
   float h=.5+.48*sin(a.x*3.+.72*sin(2.67*a.y+b)+b);
   float dusk=1.-smoothstep(.03,.93,length(l-vec2(.46*u,.31*v)));
   float band=a.x+.2*sin(a.y*3.+b)-.26*v;
   float power=.14*h+.33*dusk+.1*gauss(7.*band);
   if(weather==1)power=.075*dusk+.08*h+.04*gauss(6.*band);
   if(weather==2)power=.41*dusk+.08*h+.22*gauss(19.*(length(l*vec2(.91,1.)+vec2(.23*u,.12*v))-.49));
   if(weather==3)power=.31*gauss(5.*band)+.11*gauss(18.*(band+.23))+.14*dusk;
   if(weather==4)power=.44*dusk+.09*h+.09*smoothstep(.16,.56,l.y);
   if(weather==5)power=.07*h+.24*gauss(2.8*length(l-vec2(.31*u,.22*v)));
   if(weather==6)power=.4*h+.22*gauss(5.*band)+.28*dusk;
   // Broad depth-separated light fields follow the cut and the audio accents.
   float travel=1.-exp(-1.65*phase);
   vec2 focus=vec2(.5*cos(b+phase*.65),.35*sin(phase*.94+b));
   float bounce=gauss(2.55*length(l-focus));
   float sweep=gauss((l.y+.33*l.x+.11*sin(l.x*4.+b)-1.65*travel+.72)*8.);
   if(weather==5)power+=.16*bounce+.08*sweep;
   if(weather==0||weather==6)power+=.15*sin(3.*l.y+4.*l.x+t*1.13)*h+.08*sweep;
   if(weather==3)power+=.23*sweep;
   if(weather==4)power+=.09*bounce;
   power+=.066*energy*(bounce+.27);
   float contrast=abs(dot(tint-skyTone,vec3(.21,.72,.07)));
   power*=1.-.58*smoothstep(.42,.9,contrast);
   vec3 col=mix(tint,skyTone,clamp(power,0.,.86));
   col+=.037*gauss(6.*(a.x+.38*h-.33))-.047*dot(p,p);
   col+=(noise(gl_FragCoord.xy)-.5)*(weather==1?.035:.014);
   color=vec4(col,1.);return;
 }
 if(mode==31){
   vec2 c=uv*2.-1.;float r=length(c);
   vec3 n=normalize(vec3(c,sqrt(max(.0001,1.-r*r))));
   float f=pow(1.-n.z,2.);
   vec3 light=normalize(vec3(-.52+.17*sin(t),-.63,.63));
   vec3 m=tint*(.57+.53*dot(n,light)+.35*n.z)+vec3(.74,.84,.94)*f;
   m+=.82*pow(max(0.,dot(n,light)),39.)+.26*gauss(15.*(n.y+.41+.14*n.x));
   if(phase>0.)m+=.25*sin(14.*atan(c.y,c.x)+t+3.*r)*r;
   color=vec4(m,alpha*(1.-smoothstep(.995,1.,r)));return;
 }
 if(mode==32){
    float d=length(uv-.5);
    float band=abs(d-.472);
    color=vec4(tint,alpha*(1.-smoothstep(.016,.024,band)));return;
 }
 if(mode==33){
    // Orthographic folding of the top and right faces around the printed front.
    vec2 q=uv;
    float x=clamp(.15+.055*sin(.92*beat+phase),.085,.23);
    float y=.072;
    float za=(q.x-1.+x)/x,zb=(y-q.y)/y;
    float z=max(max(za,zb),0.);
    vec2 f=clamp((q-vec2(z*x,(1.-z)*y))/vec2(1.-x,1.-y),0.,1.);
    if(q.x<z*x||q.y>1.-z*y){color=vec4(0.);return;}
    vec2 coord=z<=0.?f:za>=zb?vec2(.93+.065*z,f.y):vec2(f.x,.08*z);
    vec4 face=texture(art,coord);
    float shade=z<=0.?1.03-.08*f.x:za>=zb?.63+.13*z:1.17;
    vec3 g=face.rgb*shade+.115*gauss((f.x+.31*f.y-.56-.4*sin(beat*1.8))*8.);
    color=vec4(g,alpha*face.a);return;
 }
 if(mode==34){
    vec4 img=texture(art,uv);
    float shine=gauss(7.*(uv.x+uv.y*.46-.74+.62*sin(.9*beat+phase)));
    vec2 texel=1.6/max(box.zw,vec2(16.));
    float top=texture(art,uv-texel).a, bot=texture(art,uv+texel).a;
    float bevel=(bot-top)*.36;
    float tone=.85+.22*(1.-uv.y)+.065*cos(uv.x*3.+beat);
    color=vec4(img.rgb*tone+bevel+.15*shine,alpha*img.a);return;
 }
 if(mode==20){color=vec4(environment(p),1.);return;}
 if(mode==0){
  float a=t*.195+.21*sin(.7*t);
  vec2 h=mat2(cos(a),sin(a),-sin(a),cos(a))*p;
  float l=h.y+.32*h.x*h.x-.17*sin(h.x*3.+t*.38)+.08*sin(t*.6);
  float d=abs(l-.58+.25*phase);
  float r=length(p*vec2(.82,1.));
  float f=gauss((l+.32)*3.)*.65+gauss((l-.35)*2.4)*.34;
  vec3 low=vec3(.008,.012,.027)+vec3(.011,.027,.066)*f;
  vec3 ink=mix(vec3(.035,.19,.67),vec3(.65,.045,.15),exposure);
  vec3 ice=mix(vec3(.15,.78,1.),vec3(1.,.41,.19),exposure);
  float b=exp(-d*6.)*(.6+.35*sin(7.*h.x+t*.6));
  vec3 ridge=ink*(.68*b+gauss(4.*d)*.45)+ice*(gauss(d*23.)*.36+gauss(d*160.)*.38+gauss((d-.063)*63.)*.12);
  low+=energy*(ridge+ink*(.54*gauss((l+.69)*5.)+.11*f));
  vec3 hi=vec3(.985,.988,1.)-vec3(.066,.052,.01)*sq(r)-vec3(.12,.081,.006)*energy*f;
  hi+=(ridge*vec3(.19,.17,.13)-vec3(.14,.08,0.)*b)*energy;
  color=vec4(mix(low,hi,white)+(noise(gl_FragCoord.xy)-.5)*.009,1.);return;
 }
 if(max(uv.x,uv.y)>1.)discard;
 if(mode==12){
    float a=.22*sin(t*.43)+.44*cos(t*.32);
    vec2 x=mat2(cos(a),sin(a),-sin(a),cos(a))*p;
    float r=length(x-vec2(.61*sin(t*.52),-.10));
    float arc=x.y+.29*cos(2.8*x.x+t*.51)-.25*x.x+.16*sin(t*.39);
    float ray=atan(x.y+.41,x.x-.25);
    float d=sin(4.*ray-1.75*t);
    vec3 ink=vec3(.006,.012,.049);
    vec3 hot=mix(vec3(1.,.26,.064),vec3(.34,.93,1.),white);
    vec3 c=ink+tint*(.13+.65*gauss(2.25*(arc+.48))+.18*gauss((r-.6)*4.));
    c+=tint*gauss((arc+.37)*9.)*(.36+.11*sin(5.*x.x+2.*t));
    c+=hot*gauss((arc-.39)*5.2)*(.21+.48*smoothstep(-.5,.77,x.x));
    c+=hot*gauss((arc-.31)*17.)*.18;
    c+=vec3(.35,.15,.75)*gauss((x.x-.76+.18*sin(t*.56))*3.)*gauss(arc*3.);
    c*=.9+.12*d+.035*cos(24.*ray+sin(t));
    c=mix(c,ink,.42*gauss(length(p*vec2(.8,1.2))*2.4));
    c+=vec3(.17,.16,.34)*phase;
    color=vec4(c+(noise(gl_FragCoord.xy)-.5)*.016,1.);return;
 }
 if(mode==13 || mode==14){
    float radius=clamp(phase,5.,min(box.z,box.w)*.5);
    vec2 b=abs(uv-.5)*box.zw-.5*box.zw+radius;
    float sd=length(max(b,0.))+min(max(b.x,b.y),0.)-radius;
    vec3 face=texture(art,uv).rgb;
    float spec=gauss((uv.x+.33*uv.y-.43*sin(beat*2.)-.39)*13.);
    vec3 metal=mix(tint,vec3(.96,.95,1.),.3+.32*sin(uv.x*9.+uv.y*13.+beat)+.44*spec);
    if(mode==13) face=mix(face,metal,.95*gauss((sd+1.)/2.5));
    color=vec4(mode==14?metal:face,alpha*(1.-smoothstep(-1.9,0.,sd)));return;
 }
 if(mode==15){
    float pos=uv.x*.82+uv.y*.18;
    vec3 cold=mix(vec3(.31,.91,1.),vec3(.82,.75,1.),smoothstep(.02,.53,pos));
    vec3 col=mix(cold,tint,smoothstep(.48,.95,pos));
    col+=.38*gauss((pos-fract(beat*.37)*1.55+.24)*7.);
    color=vec4(col,texture(art,uv).a*alpha);return;
 }
 if(mode==11){
   float h=phase*.56;
   float x=p.x+.36*sin(.68*h+p.y*3.)-.2*p.y;
   float d=p.y+.28*cos(x*3.+h)-.24*x;
   float z=.5+.5*cos(d*6.2+1.8*sin(x*2.+h));
   float f=gauss((d+.4*sin(.4*h+x))*5.4);
   float g=gauss((d-.14+.24*cos(h+x))*7.2);
   vec3 pale=mix(vec3(.45,.47,.996),vec3(.885,.895,1.),z);
   pale=mix(pale,vec3(.94,.77,.975),.42+.4*sin(x*4.-h*.5));
   pale=mix(pale,vec3(.978,.987,1.),f*.66+g*.26);
   pale=mix(pale,vec3(.42,.62,1.),.47*gauss((x*.8+d+.42)*3.4));
   vec3 dark=vec3(.018,.032,.056)+vec3(.034,.083,.115)*z+vec3(.014,.24,.219)*f*f+vec3(.09,.083,.25)*g;
   vec3 col=mix(dark,pale,tint.r);
   color=vec4(col+(noise(gl_FragCoord.xy)-.5)*.021,alpha);return;
 }
 if(mode==8 || mode==21){
   float radius=min(min(box.z,box.w)*.5,phase);
   vec2 b=abs(uv-.5)*box.zw-.5*box.zw+radius;
   float dst=length(max(b,vec2(0)))+min(max(b.x,b.y),0.)-radius;
   color=vec4(mode==21?surface(uv-.5,tint):tint,(1.-smoothstep(-1.65,0.,dst))*alpha);return;
 }
 if(mode==9){
   vec2 r=(uv-.5)*2.;
   float ang=atan(r.y,r.x),t=phase;
   float dist=length(r);
   float arc=ang+.46*t;
   float n=sin(3.*arc-t*.83)*.093+sin(2.*arc+t*.76)*.08;
   float curve=dist-.6-n;
   float env=sin(arc*2.-t)*.086+.114;
   float w=curve/env;
   float filament=cos(w*58.+sin(5.*arc+t)*1.7);
   float sharp=pow(sat(.5+.5*filament),5.);
   float glow=exp(-w*w*.8);
   vec3 hue=mix(tint,vec3(.83,.99,1.),sat(.34+.35*cos(3.*arc)+.4*sharp));
   float light=pow(sat(cos(arc*2.+t*.37)),13.);
   float k=glow*(.19+.75*sharp)+.3*exp(-abs(curve)*8.)+.26*light*glow;
   color=vec4(hue+vec3(.47)*light,alpha*min(k,1.)*smoothstep(1.,.83,dist));return;
 }
 if(mode==10){
   vec2 r=(uv-.5)*2.;
   float t=phase;
   float a=r.y-.27*sin(r.x*3.4-t*.9)-.16*cos(r.x*4.+t*.72);
   float w=a/(.11+.19*sq(sin(3.1*r.x+t*.56)));
   float stripes=.5+.5*cos(w*43.+r.x*11.);
   vec3 c=mix(tint,vec3(.84,.96,1.),.14+.3*sin(4.*r.x-t)+.43*stripes);
   float k=exp(-w*w*.62)*(.29+.72*pow(stripes,6.))+.21*exp(-abs(a)*4.);
   color=vec4(c,alpha*k);return;
 }
 vec4 s=texture(art,uv);
 if(mode==22){color=vec4(surface(uv-.5,tint),s.a*alpha);return;}
 if(mode==24){
   vec2 tiles=uv*box.zw/108.;
   vec4 m=texture(pattern,fract(tiles+vec2(.29*beat,0.)));
   float mask=mix(1.,s.a,smoothstep(0.,.62,phase));
   color=vec4(mix(m.rgb,tint,smoothstep(.61,1.,phase)),alpha*mask*mix(m.a,1.,smoothstep(.6,.97,phase)));return;
 }
 if(mode==25){
    float x=clamp(uv.x,0.,1.);
    float f=smoothstep(.0,.57,phase-.41*x);
    vec2 q=vec2(uv.x,(uv.y-.5)/(1.-.34*(1.-f))+.5-.43*(1.-f));
    float visible=step(0.,q.y)*step(q.y,1.);
    float m=texture(art,q).a*visible;
    float flare=gauss(13.*(phase-.48*x-.43));
    color=vec4(mix(tint,skyTone,.58*flare),m*alpha*smoothstep(.02,.62,f));return;
 }
 if(mode==23){color=vec4(tint,s.a*alpha*smoothstep(uv.x-.015,uv.x+.015,phase));return;}
 vec3 c=tint;float opacity=s.a;
 if(mode==2){
   float v=p.x+p.y*.34+.25*sin(phase+t*.56);
   vec3 a=mix(vec3(.035,.25,1.),vec3(.04,.73,.95),white*.03);
   vec3 g=mix(a,vec3(.09,.83,1.),smoothstep(-.61,.14,v));
   g=mix(g,vec3(.53,.29,1.),smoothstep(.06,.6,v));
   g=mix(g,vec3(1.,.28,.61),smoothstep(.44,.85,v));
   c=g*tint;
 }
 if(mode==3){
   float d=(s.r-.5)*255.;
   float edge=exp(-.067*max(0.,d));
   vec2 n=normalize((s.gb-.5)*2.+.00001);
   float x=p.x+.18*sin(.72*t+phase), y=p.y;
   float u=x+.42*y-.14*sin(3.*y+t*.47);
   float v=y-.19*sin(x*4.2+t*.43)+.16*x;
   float q=u+n.x*edge*.38+n.y*edge*.25+.045*sin(v*8.);
   float h=v+n.y*edge*.27-n.x*edge*.16;
   float f=sin(8.*q-4.*h+.7*sin(t*.37));
   vec3 sky=mix(tint*.21,tint*1.12+.04,smoothstep(-.82,.87,f));
   sky+=vec3(.16,.17,.21)*gauss((h-.13)*7.);
   sky+=vec3(.56,.77,.98)*gauss((h-.22)*22.)*.65;
   sky+=vec3(.88,.91,1.)*(.7*gauss((q-.31)*16.)+.52*gauss((q+.41)*13.));
   sky+=tint*.45*gauss((h+.12)*10.);
   float rim=gauss((d-4.)*.51)+.55*gauss((d-15.)*.28);
   float gleam=pow(abs(dot(n,vec2(cos(.58*t+phase),sin(.58*t+phase)))),9.);
   sky+=mix(vec3(.87,.97,1.),tint,.4)*rim*(.36+.94*gleam);
   sky+=edge*(.1+gleam*.68)*vec3(.77,.92,1.);
   sky+=tint*(gauss((q+.23)*48.)*.4+gauss((q-.54)*35.)*.55);
   c=sky;
 }
 if(mode==4)c=s.rgb;
 if(mode==5){
    vec2 f=abs(uv-.5)*2.;
    opacity=exp(-4.*dot(f,f))*pow(max(0.,1.-f.x*f.x),2.0)*pow(max(0.,1.-f.y*f.y),2.0);
 }
 if(mode==6)opacity=1.;
 if(mode==7){float v=p.x-.9*phase; c=mix(tint,vec3(.067,.58,.99),smoothstep(-.018,.018,v));}
 color=vec4(c,alpha*opacity);
}
