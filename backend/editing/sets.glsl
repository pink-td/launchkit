uniform int scene,finish,lightRig;
uniform vec3 accent,spill,paper,ink;
float stripe(float x,float n){return abs(fract(x*n+.5)-.5);}
float ridge(float x,float k){return exp(-abs(x)*k);}
float ring(float d,float r,float w){return gauss((d-r)*w);}
float spot(vec2 a,float k){return exp(-k*dot(a,a));}
vec2 turn(vec2 p,float a){return mat2(cos(a),sin(a),-sin(a),cos(a))*p;}
vec3 environment(vec2 p){
 float t=beat*.38;
 float drift=.12*sin(t);
 vec2 q=turn(p,.13*sin(t*.8));q+=vec2(.06*cos(t),drift*.52);
 vec2 v=q-vec2(.62,.42);
 float x=q.x,y=q.y,d=length(v),a=atan(v.y,v.x),r=length(q);
 float h=y+x*.3+.1*cos(3.*x+t);
 float w=sin(t+4.*x)+cos(6.*y-t);
 float z=stripe(h,4.);
 vec2 grid=fract(q*13.)-.5;
 float g=min(abs(grid.x),abs(grid.y));
 float b=0.,l=0.,k=0.;
 if(scene==0){b=.55*smoothstep(.05,.42,stripe(x-.44*y+t*.08,2.));l=.35*spot(v,5.);}
 if(scene==1){b=fract(d*5.)*.7;k=.2*ridge(stripe(d,5.),26.);}
 if(scene==2){b=.5*abs(x+y)+.3*step(0.,y+.48*x);l=.5*step(.19,x-y);}
 if(scene==3){b=.65*ring(d,.51,5.);l=ring(d,.42,38.);}
 if(scene==4){b=.75*gauss((y+x*x-.48)*9.);k=.23*gauss((y+x*x-.56)*22.);}
 if(scene==5){l=.3+.31*sin(8.*x-3.*y+t)+.1*noise(vec2(q.y*800.,floor(x*4.)));k=.36*gauss((x-y*.5)*6.);}
 if(scene==6){l=.8*ring(d,.52,13.);k=.48*ring(d,.62,27.);b=.44*ring(d,.42,11.);}
 if(scene==7){l=.4*pow(abs(sin(52.*x+8.*y*y)),9.);b=.36*gauss(x*4.);}
 if(scene==8){l=.55*abs(sin(4.*h+w+t));b=.58*pow(cos(w)*cos(w),6.);}
 if(scene==9){l=.81*ridge(x-.81*y-.45,8.);b=.4*step(x,.81*y-.2);}
 if(scene==10){b=1.3*ring(d,.58,5.);l=1.4*ring(d,.58,150.);k=ring(d,.59,37.)*.38;}
 if(scene==11){l=step(.91,noise(floor(q*128.)))*spot(fract(q*128.)-.5,25.)*(.6+.4*cos(94.*x+t));b=spot(v,6.);}
 if(scene==12){b=.94*spot(vec2(x-drift*2.,y+.63),3.);l=.28*gauss((x+drift*4.)*4.);}
 if(scene==13){b=1.2*ridge(h-.32,12.);l=ring(h,.32,240.);}
 if(scene==14){b=ring(d,.43,9.);k=ring(d,.38,43.);l=.37*ring(d,.41,108.)*(1.+cos(a+t));}
 if(scene==15){b=.84*ring(d,.46,9.);k=ring(d,.5,53.);l=.72*ring(d,.38,19.);}
 if(scene==16){b=.65*stripe(x+.21*y,6.);l=.5*pow(abs(sin(x*38.+7.*y)),8.);k=.38*stripe(y,3.);}
 if(scene==17){float j=length(grid);b=.76*ring(j,.29,18.);l=ring(j,.22,20.)*step(0.,grid.y);}
 if(scene==18){b=.5+.4*sin(d*22.-t);k=.25*ring(d,.48,3.);l=.52*ridge(stripe(d-.03*t,4.),32.);}
 if(scene==19){vec2 tile=abs(fract(q*4.)-.5);l=.8*gauss((max(tile.x,tile.y)-.43)*25.);b=.67*tile.x;}
 if(scene==20){b=.92*spot(v,3.);k=.64*spot(q+vec2(.62,.35),6.);}
 if(scene==21){b=.9*gauss((h-.34)*9.);k=.65*gauss((h-.21)*10.);l=ring(h,.28,45.);}
 if(scene==22){b=ring(d,.72,6.);k=.65*ring(d,.56,8.);l=.68*ring(d,.89,9.);}
 if(scene==23){b=.65*spot(v,5.)+.42*spot(q+vec2(.81,.36),9.);l=.62*spot(q-vec2(.62,-.32),14.);k=.45*spot(q-vec2(-.5,.37),8.);}
 if(scene==24){b=.43+.4*sin(5.*a+t+3.*d);k=.28*ring(d,.62,6.);}
 if(scene==25){vec2 hc=q*vec2(12.,7.);hc.x+=.5*floor(hc.y);vec2 e=abs(fract(hc)-.5);b=.54*ridge(max(e.x,.56*e.x+e.y)-.48,42.);}
 if(scene==26){b=.64*ridge(stripe(x+y,18.),27.);l=.15*spot(v,8.);}
 if(scene==27){b=.64*ring(length(vec2(x-clamp(x,-.48,.48),y)),.33,41.);l=.14*ridge(h,4.);}
 if(scene==28){b=.48*ring(d,.48+.021*sign(sin(a*36.+t)),46.);l=.12*ring(d,.62,104.);}
 if(scene==29){b=.37*fract(2.4*(x-abs(y)));l=.087*ridge(h+.2,8.);}
 if(scene==30){b=.48*smoothstep(.17,.25,stripe(x+.45*y,.98))*smoothstep(.08,.13,stripe(y,1.3));l=.28*spot(v,3.);}
 if(scene==31){b=.55*ridge(x-.51,4.);k=.15*step(.51,x);l=.32*gauss((h+.2)*6.);}
 if(scene==32){b=.64*spot(v,2.);k=.28*smoothstep(.43,.45,d);l=.61*spot(v,13.);}
 if(scene==33){b=.74*smoothstep(.11,.33,y+.17*cos(x*4.-t));k=.19*ridge(h-.43,6.);}
 if(scene==34){b=.51*pow(abs(sin(13.*x+t)),6.)+.22*x;l=.38*ridge(h,4.);}
 if(scene==35){b=.88*ridge(stripe(d+.13*cos(a*3.+t),6.),19.);k=.3*spot(v,4.);}
 if(scene==36){l=.34*ring(r,.6,210.);b=ring(r,.59,48.)*(.6+.4*sin(13.*atan(y,x)+t*4.));}
 if(scene==37){b=.46*ridge(stripe(x,29.),12.);l=.49*ridge(y-drift,38.);}
 if(scene==38){vec2 m=q*vec2(58.,19.);m.y-=t*2.+noise(vec2(floor(m.x),1.))*9.;l=spot((fract(m)-.5)*vec2(7.,2.),3.)*.56;b=spot(v,4.);}
 if(scene==39){b=.87*ridge(stripe(h+.18*sin(3.*x+t),9.),20.);k=.4*ridge(h+.19,11.);}
 if(scene==40){b=.42*ridge(g,62.);k=.32*spot(grid,140.);}
 if(scene==41){b=.52*ridge(stripe(w+x,3.),20.);}
 if(scene==42){b=.45*(ridge(x,211.)+ridge(y,211.))+.19*ridge(g,42.);k=.56*step(.91,noise(floor(q*13.)))*spot(grid,32.);}
 if(scene==43){b=.54*ridge(stripe(d,11.),25.)+.27*ridge(stripe(a,5.),26.);}
 if(scene==44){b=spot(grid,44.)*(.55+.34*sin(8.*x+t));}
 if(scene==45){b=.58*step(.24,stripe(d,8.));}
 if(scene==46){b=.84*smoothstep(.0,.012,.16-length(max(abs(q-vec2(.76,.27))-vec2(.3,.23),0.)));}
 if(scene==47){b=.68*step(.44,stripe(a+t*.06,5.));}
 if(scene==48){b=.71*step(length(grid),.23+.091*w);}
 if(scene==49){b=.62*step(.47,noise(vec2(floor(x*63.),1.)))*step(.51,x);}
 if(scene==50){b=.72+.46*sin(15.*h+t);k=.46*ridge(h-.32,13.);}
 if(scene==51){b=.58+.55*cos(3.*a+13.*d-t);l=.12*ring(d,.58,7.);}
 if(scene==52){b=.68*gauss((h+.13*sin(6.*x+t))*8.);k=.25*gauss((h-.28)*8.);}
 if(scene==53){b=.48+.45*cos(4.*w+t);l=.19*pow(abs(sin(2.*w)),15.);}
 if(scene==54){b=.68*ridge(stripe(h+.17*cos(4.*x),19.),10.);k=.23*spot(v,6.);}
 if(scene==55){b=.82*spot(vec2(x*.72,y+.68),4.);l=.16*pow(abs(cos(x*7.+x*y*11.+t)),7.);}
 if(scene==56){b=.83*ridge(sin(w*3.+t)+cos(x*9.),4.);}
 if(scene==57){b=ring(length(fract(q*4.)-.5),.39,22.)*.68;k=.16*spot(v,3.);}
 if(scene==58){b=.63*ridge(stripe(y+.04*sin(x*14.+t),9.),9.);l=.22*spot(q+vec2(.6,.28),4.);}
 if(scene==59){b=.68*gauss((x-.71+.44*abs(y))*6.);l=.16*ridge(stripe(x-abs(y),7.),9.);}
 float border=smoothstep(.22,.93,length(p*vec2(1.,1.48)));
 float intensity=(.28+.61*border)*(.87+energy*.25);
 vec3 col=mix(paper,spill,clamp(b*intensity,0.,1.));
 col=mix(col,accent,clamp(k*intensity,0.,.54));
 col+=vec3(l*intensity);
 return col+(noise(gl_FragCoord.xy)-.5)*.016;
}
vec3 surface(vec2 p,vec3 base){
 float h=p.x+.52*p.y, t=beat*.38;
 float f=lightRig==0?h:lightRig==1?length(p-.34):p.y-.43*p.x;
 float b=gauss((f-.36*sin(t))*9.);
 float r=sin(f*9.+t);vec3 c=base;
 if(finish==1)c+=.085*r;
 if(finish==2)c+=.17*r+.21*gauss((r-.5)*7.);
 if(finish==3)c=mix(c,spill,.17)+.12*b+.07*(noise(gl_FragCoord.xy)-.5);
 if(finish==4)c=mix(c,spill,.19)+.28*b;
 if(finish==5)c+=.106*cos(f*7.+vec3(0.,2.1,4.2)+t);
 if(finish==6)c+=.05-.13*length(p);
 if(finish==7)c+=.17*smoothstep(.43,.5,r);
 if(finish==8)c+=.14*(noise(gl_FragCoord.xy)-.5);
 if(finish==9)c+=.115*r+.08*(noise(vec2(p.x,gl_FragCoord.y))-.5);
 return mix(base,c,.56);
}
