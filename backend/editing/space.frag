#version 330
in vec2 uv;out vec4 color;
uniform int style,surfaceMode;
uniform vec3 surface,lightA,lightB;
uniform float time, phase, impact;
uniform vec2 focus;
float peak(float x){return exp(-x*x);}
void main(){
  vec2 p=(uv-.5)*vec2(1.78,1.);
  float angle=.44+.44*sin(.57*time)+.43*phase;
  vec2 q=mat2(cos(angle),sin(angle),-sin(angle),cos(angle))*p;
  vec2 m=q+.26*vec2(sin(.84*time),cos(.63*time));
  float slope=.32*sin(2.15*m.x+.55*time)+.22*m.x*m.x;
  float y=m.y+slope;
  float f=.5+.5*cos(4.*y+1.55*phase);
  float edge=peak((y-.16)*7.);
  float pool=peak(1.74*length(p-(focus-.5)*vec2(1.78,1.)));
  vec3 c=surface;
  if(style==0||style==3){
    float band=q.x+.18*q.y+.4*sin(time*.6);
    float shade=smoothstep(.08,.29,band)-smoothstep(.48,.65,band);
    c+=.037*f+.05*pool;
    c-=.068*shade+.04*(uv.y-.5);
    c=mix(c,lightA,.091*peak(3.*(y+.14))+.054*impact);
  }else if(style==1){
    c+=lightB*(.17*edge+.115*peak(3.5*y));
    c+=lightA*(.09*pool+.12*peak(3.*(y+.48))+.074*impact);
    c+=vec3(.03,.036,.042)*f;
  }else if(style==2){
    c=surface*(.86+.14*f+.21*pool-.09*dot(p,p));
    c=mix(c,lightB,.19*edge+.12*peak(4.*(y-.04))+.08*impact);
  }else{
    vec2 v=p-vec2(.41*sin(1.57*phase+time),.26*cos(time*.62));
    float a=atan(v.y,v.x),r=length(v);
    float field=r+.095*sin(3.*a+.6*time)+.16*cos(2.*a-.59*time);
    c+=lightA*(.38*peak((field-.72)*4.)+.12*edge);
    c+=lightB*(.16*peak(17.*(field-.75))+.29*peak(5.*(field-.49))+.1*f);
    c+=.066*peak(48.*(field-.70))+.046*impact;
  }
  // Backlit layers of folded paper. The sweep bends around the action.
  vec2 a=q+vec2(.12*sin(time*.71),.13*cos(time*.64));
  float bend=a.y+.31*sin(2.3*a.x+time*.58)+.13*phase-.056*impact;
  float ridge=abs(bend+.063*pool);
  float reveal=smoothstep(.17,.62,length(p));
  vec3 dye=mix(lightA,lightB,.5+.47*sin(a.x*4.+time*.75));
  float cut=peak(35.*(ridge-.392))+.22*peak(103.*(ridge-.352));
  float satin=peak(7.*(ridge-.42));
  if(style==0||style==3){
    c=mix(c,dye,.19*satin*reveal);
    c+=reveal*(.092*cut-.111*peak(14.*(ridge-.339)));
  }else if(style==1||style==4){
    c+=reveal*(dye*(.36*satin+.29*cut)+.12*cut);
  }else{
    c=mix(c,dye,.38*satin*reveal);
    c+=.086*cut*reveal;
  }
  c+=.04*impact*pool-.03*dot(p,p);
  if(surfaceMode==0){
    // A quiet pause with a single moving pool of light beneath the word.
    c=mix(c,surface,.80)+.03*pool;
    c+=.10*dye*peak(3.*(length(p-vec2(.48*sin(.74*time),.09))-.71));
  }
  if(surfaceMode==2){
    // Sweep concentric arcs across the peripheral field in camera space.
    vec2 v=p+vec2(.45*cos(.52*time),.22*sin(.74*time));
    float r=length(v);
    float radial=r+.082*sin(2.7*q.x+.65*time)-.13*phase-.041*impact;
    float g=fract(radial*3.1);
    float spec=peak((g-.5)*25.)*.15+peak((g-.41)*5.)*.075;
    float shadow=peak((g-.59)*9.)*.11;
    c=mix(c,surface,.42)+reveal*((.51+dye)*spec-shadow);
    c+=.063*dye*impact;
  }
  if(surfaceMode==3){
    // Diffused pigment through frosted glass. Follow the focal path, leaving room for the subject.
    vec2 h=p-vec2(.46*cos(time*.64),.29*sin(time*.96));
    float orbit=peak(1.9*length(h))+.34*pool;
    float glint=peak(9.*(h.x+.16*sin(3.*h.y+.64*time)));
    c=mix(surface,lightA,clamp(.34*orbit+.08*impact,0.,.46));
    c=mix(c,lightB,.24*peak(2.*length(h+vec2(.62,.35))));
    c+=.047*glint*reveal;
  }
  if(surfaceMode==4){
    // Narrow moving apertures, keyed to the contact sounds.
    vec2 b=vec2(p.x+.43*p.y,p.y);
    float k=b.x+.19*time+.05*sin(.83*time)+.012*impact;
    float cell=fract(5.*k);
    float strip=pow(cell,6.)*(.22+.22*impact);
    c=mix(surface,dye,(strip+.29*peak((k-floor(k)-.44)*4.))*(.29+.71*reveal));
    c+=reveal*(.069*peak((cell-.965)*34.)-.068*peak((cell-.18)*6.));
  }
  if(surfaceMode==5){
    // A travelling halftone wave, phase-locked to the changing subject.
    vec2 grid=p*vec2(76.)+vec2(.73*time,.9*sin(.65*time));
    float radius=length(p-vec2(.56*sin(.68*time),.2*cos(.95*time)));
    float swell=.5+.5*cos(12.*radius-3.5*time-1.4*impact);
    float seed=1.-smoothstep(.03,.09+.21*swell,length(fract(grid)-.5));
    c=mix(surface,dye,.12*pool+reveal*(.34*seed+.07*swell));
    c+=.062*peak((radius-.59)*10.)*impact;
  }
  color=vec4(c,1.);
}
