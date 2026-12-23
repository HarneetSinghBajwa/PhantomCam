#version 330
uniform sampler2D roomTex,sourceTex,maskTex,releaseTex;
uniform float t, radius;
uniform vec2 center, eyeA, eyeB;
uniform int kind, passID, gold;
out vec4 color;
const vec2 size=vec2(1280,720);
float hash(vec2 v){return fract(52.982*fract(dot(v,vec2(.06711056,.00583715))));}
float eye(vec2 p,vec2 a){
    vec2 delta=(p-a)*vec2(.82,1.42);
    float d=dot(delta,delta);
    return exp(-d/192.)*.54+exp(-d/15.)*1.13;
}
void main(){
    vec2 p=gl_FragCoord.xy;
    vec2 uv=p/size;
    vec3 room=texture(roomTex,uv).rgb;
    if(passID==1){color=vec4(room,1);return;}
    vec3 person=texture(sourceTex,uv).rgb;
    float alpha=texture(maskTex,uv).r;
    float event=texture(releaseTex,uv).r;
    float left=1.-smoothstep(event-.015,event+.012,t);
    float edge=1.-smoothstep(0.,.023,abs(t-event));
    if(kind==2){
        // Swirl the foreground into the ring, leaving the room undistorted.
        vec2 d=p-center;
        float distance=length(d);
        float ang=atan(d.y,d.x);
        float open=smoothstep(.035,.28,t)*(1.-smoothstep(.72,1.,t));
        float progress=smoothstep(.26,.71,t);
        float theta=progress*(.5+2.8*exp(-distance*.006));
        vec2 src=(center+mat2(cos(theta),-sin(theta),sin(theta),cos(theta))*d/max(.02,1.-progress))/size;
        float valid=float(all(greaterThanEqual(src,vec2(0))) && all(lessThanEqual(src,vec2(1))));
        float opacity=texture(maskTex,src).r*valid*(1.-smoothstep(.57,.70,t));
        float wave=sin(ang*9.+t*25.)*3.+sin(ang*19.-t*31.)*2.+sin(ang*63.+t*42.)*1.6;
        float delta=distance-radius;
        float swirl=sin(ang*5.-distance*.065+t*27.+sin(ang*7.+distance*.008)*1.8);
        vec3 base=gold==1?vec3(1.,.40,.025):vec3(.40,.17,1.);
        vec3 accent=gold==1?vec3(1.,.83,.34):vec3(.12,.88,1.);
        float inner=1.-smoothstep(-7.,4.,delta);
        vec3 tunnel=vec3(.025,.018,.086)+base*(.08+.13*swirl)*smoothstep(0.,radius,distance);
        float trail=1.-smoothstep(32.*t,32.*t+.25,mod(ang+1.57,6.283185));
        float path=abs(delta+wave);
        vec3 glow=base*exp(-abs(delta)/34.)*.8+accent*exp(-path/9.);
        glow+=vec3(.95,.97,1.)*(1.-smoothstep(0.,3.75,path));
        glow+=accent*.85*exp(-abs(delta-10.-wave*1.7)*.33);
        glow+=base*exp(-abs(delta+15.+sin(ang*11.+t*35.)*9.)*.27);
        vec3 back=mix(room,tunnel,open*inner);
        vec3 result=mix(back,texture(sourceTex,src).rgb,opacity);
        result+=glow*trail*smoothstep(0.,.065,t)*(1.-smoothstep(.81,.99,t));
        result+=accent*.56*exp(-distance*.012)*exp(-abs(t-.915)*58.);
        color=vec4(result,1);
    }else if(kind==3){
        // Light originates at the contact point and follows the release front.
        float radial=length(center-p);
        float pulse=smoothstep(.0,.035,t)*(1.-smoothstep(.04,.22,t));
        float flare=exp(-radial/87.)*pulse;
        float ripple=exp(-abs(radial-770.*t)/5.)*pulse;
        float fire=alpha*(.72*edge+.33*exp(-abs(event-t)*17.));
        vec3 result=mix(room,person,alpha*left);
        result+=mix(vec3(1.,.28,.035),vec3(1.,.91,.55),hash(floor(p*.5)))*fire;
        result+=vec3(1.,.63,.21)*(flare+.6*ripple);
        result+=vec3(1.,.87,.6)*flare*exp(-abs(p.y-center.y)*.23);
        color=vec4(result,1);
    }else{
        bool dove=kind==1;
        float flash=exp(-abs(t-.137)*66.);
        float atmosphere=smoothstep(.018,.17,t)*(1.-smoothstep(.54,.92,t));
        float vig=dot(uv-.5,uv-.5);
        vec3 ink=dove?vec3(.98,.94,.80):vec3(.075,.043,.088);
        float shine=(eye(p,eyeA)+eye(p,eyeB))*smoothstep(.0,.066,t)*(1.-smoothstep(.165,.27,t));
        if(passID==2){
            person=mix(person,ink,.30*atmosphere+edge*.68);
            person+=dove?vec3(.38,.31,.18)*edge:vec3(1.,.024,.012)*shine;
            color=vec4(person,alpha*left);
        }else{
            vec3 tint=dove?vec3(.98,.9,.70):vec3(.51,.024,.06);
            color=vec4(mix(room,ink,atmosphere*(.08+vig*.72))+tint*flash*.65,1);
        }
    }
}
