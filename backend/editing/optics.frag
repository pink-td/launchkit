#version 330
in vec2 uv;out vec4 color;
uniform sampler2D prevFrame, nextFrame, stencil;
uniform int fx;
uniform float k, tick;
uniform vec4 lens, lensB;
uniform vec2 portal;
uniform vec3 flare;
vec2 camera(vec2 p, vec4 c){
    p=(p-.5)*vec2(1.77778,1.);
    float a=c.w;
    p=mat2(cos(a),sin(a),-sin(a),cos(a))*p;
    return p/vec2(1.77778,1.)/c.z+.5+c.xy;
}
vec2 reflectUV(vec2 p){return 1.-abs(1.-mod(p,2.));}
float noise(vec2 p){return fract(52.982*fract(dot(p,vec2(.06711056,.00583715))));}
void main(){
  vec2 p=uv-.5;
  vec2 a=camera(uv,lens),b=camera(uv,lensB);
  float blend=k;
  float power=sin(k*3.14159265);
  float gleam=0.;
  vec2 flowA=vec2(0.),flowB=vec2(0.);
  if(fx==1){
    float u=smoothstep(.0,.95,k);
    a=.5+(a-.5)*(1.-.94*u);
    b=.5+(b-.5)*(.30+.70*smoothstep(.28,1.,k));
    blend=smoothstep(.39,.74,k-.18*length(p));
    flowA=.26*p;flowB=.18*p;
  }else if(fx==2){
    vec2 q=p*portal*mix(1.54,.58,k)+.5;
    float tone=texture(stencil,clamp(q,0.,1.)).a;
    if(abs(q.x-.5)>.50||abs(q.y-.5)>.50)tone=0.;
    blend=mix(smoothstep(.48,.89,k),smoothstep(.03,.41,k),tone);
    a=.5+(a-.5)*(1.-.44*k);
    b=.5+(b-.5)*(.64+.36*k);
    flowA=.11*p; flowB=.04*p;
  }else if(fx==3){
    float edge=uv.x+.25*uv.y+sin(uv.y*4.+k*3.)*.035-1.58*k+.153;
    blend=1.-smoothstep(-.025,.025,edge);
    gleam=(.61*exp(-abs(edge)*22.)+.56*exp(-abs(edge)*130.))*power;
    a.y-=.09*k; b.x+=.12*(1.-k);
    flowA=vec2(.046,-.01);flowB=flowA;
  }else if(fx==4){
    float t=k*1.27,s=(k-1.)*1.27;
    a=mat2(cos(t),sin(t),-sin(t),cos(t))*(a-.5)*(1.-.49*k)+.5;
    b=mat2(cos(s),sin(s),-sin(s),cos(s))*(b-.5)*(.51+.49*k)+.5;
    flowA=vec2(-p.y,p.x)*.31;flowB=flowA;
    blend=smoothstep(.36,.64,k);
  }else if(fx==5){
    a.x+=k*.86;b.x-=(1.-k)*.86;
    flowA=vec2(.224,0.);flowB=flowA;
    blend=smoothstep(.87-uv.x*.74-.08,.87-uv.x*.74+.08,k);
  }
  vec3 value;
  if(fx!=0){
    vec3 total=vec3(0.);
    for(int i=0;i<11;i++){
      float v=(float(i)/10.-.5)*power;
      total+=mix(texture(prevFrame,reflectUV(a+v*flowA)).rgb,texture(nextFrame,reflectUV(b+v*flowB)).rgb,blend);
    }
    value=total/11.+gleam*(flare+.24)+.02*power;
  }else value=texture(prevFrame,reflectUV(a)).rgb;
  value+=.012*(noise(gl_FragCoord.xy+floor(tick*23.))-.5);
  color=vec4(value,1.);
}
