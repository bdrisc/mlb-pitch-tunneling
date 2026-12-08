/* Phase 6: fixed-eye optical geometry, not measured gaze or a recognition model. */
const Perceptual=(()=>{
 const rad=180/Math.PI, front=17/12, radius=1.45/12, N=100;
 const vec=(a,b)=>a.map((v,i)=>v-b[i]), norm=a=>Math.hypot(...a), dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0), cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
 const position=(p,t)=>[p.x+p.vx*t+.5*p.ax*t*t,p.y+p.vy*t+.5*p.ay*t*t,p.z+p.vz*t+.5*p.az*t*t];
 function plane(p,y){let d=y-p.y,disc=p.vy*p.vy+2*p.ay*d;return disc>0&&p.vy<0?2*d/(p.vy-Math.sqrt(disc)):NaN;}
 function valid(p,t){return Number.isFinite(t)&&t>=p.start-1e-9&&t<=p.visualEnd+1e-9;}
 function eye(p,q,side='auto'){let h=side==='auto'?(p.hand===q.hand?p.hand:null):side;return ['L','R'].includes(h)?[h==='R'?-2.5:2.5,0,5.5]:null;}
 function angle(a,b,e){let u=vec(a,e),v=vec(b,e);return norm(u)>0&&norm(v)>0?Math.atan2(norm(cross(u,v)),dot(u,v))*rad:NaN;}
 function sample(p,q,t,u,e){if(!e||!valid(p,t)||!valid(q,u))return null;let a=position(p,t),b=position(q,u),theta=angle(a,b,e),ra=norm(vec(a,e)),rb=norm(vec(b,e));return Number.isFinite(theta)&&ra>radius&&rb>radius?{angle:theta,sizeDelta:Math.abs(2*Math.asin(radius/ra)-2*Math.asin(radius/rb))*rad,xz:12*Math.hypot(a[0]-b[0],a[2]-b[2])}:null;}
 function decision(p,mode,value){return mode==='distance'?plane(p,front+value):p.visualEnd<p.end-1e-9?NaN:p.end-value/1000;}
 function compute(p,q,mode,value,side='auto'){
  let e=eye(p,q,side),t=decision(p,mode,value),u=decision(q,mode,value),point=sample(p,q,t,u,e);
  if(!point)return {eye:e,point:null,profile:null,eyeRange:null};
  let span=Math.min(t-p.start,u-q.start),profile=null;
  if(span>1e-8){let points=Array.from({length:N+1},(_,i)=>{let elapsed=span*i/N;return {ms:elapsed*1000,angle:sample(p,q,p.start+elapsed,q.start+elapsed,e)?.angle??NaN};});
   if(points.every(x=>Number.isFinite(x.angle))){let mean=points.reduce((s,r,i)=>s+r.angle*(i===0||i===N?.5:1),0)/N,peak=Math.max(...points.map(x=>x.angle)),last=Math.min(.05,span),end=points[N].angle,prior=sample(p,q,p.start+span-last,q.start+span-last,e).angle;profile={ms:span*1000,mean,peak,rate:(end-prior)/last,release:points[0].angle,end,points};}}
  let range=[];for(let dx of [-.5,0,.5])for(let dy of [-.5,0,.5])for(let dz of [-.5,0,.5]){let v=sample(p,q,t,u,[e[0]+dx,e[1]+dy,e[2]+dz]);if(v)range.push(v.angle);}
  return {eye:e,point,profile,eyeRange:[Math.min(...range),Math.max(...range)]};
 }
 function fullProfile(p,q,side='auto',alignment='elapsed'){
  let e=eye(p,q,side);if(!e)return null;
  let lo=0,hi=Math.min(p.visualEnd-p.start,q.visualEnd-q.start);
  if(alignment==='remaining'){if(p.visualEnd<p.end-1e-9||q.visualEnd<q.end-1e-9)return null;lo=Math.max(p.end-p.visualEnd,q.end-q.visualEnd);hi=Math.min(p.end-p.start,q.end-q.start);}
  if(hi-lo<=1e-8)return null;
  let points=Array.from({length:N+1},(_,i)=>{let x=alignment==='remaining'?hi-(hi-lo)*i/N:lo+(hi-lo)*i/N;let t=alignment==='remaining'?p.end-x:p.start+x,u=alignment==='remaining'?q.end-x:q.start+x;return {ms:x*1000,angle:sample(p,q,t,u,e)?.angle??NaN};});
  if(!points.every(x=>Number.isFinite(x.angle)))return null;
  return {ms:(hi-lo)*1000,mean:points.reduce((s,r,i)=>s+r.angle*(i===0||i===N?.5:1),0)/N,peak:Math.max(...points.map(x=>x.angle)),points};
 }
 function sensitivity(p,q,side='auto'){let e=eye(p,q,side);return [...[100,125,150,175,200,225].map(ms=>({label:ms+' ms',point:sample(p,q,decision(p,'time',ms),decision(q,'time',ms),e)})),{label:'23.8 ft',point:sample(p,q,decision(p,'distance',23.8),decision(q,'distance',23.8),e)}];}
 return {position,angle,eye,sample,compute,sensitivity,fullProfile};
})();
if(typeof module!=='undefined')module.exports=Perceptual;
