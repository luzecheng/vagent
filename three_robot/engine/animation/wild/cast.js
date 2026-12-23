// WildHeart • local +Z faces forward. Every joint is evaluated from absolute time.
import * as T from 'three';
const {sin,cos,PI,abs,max,min,pow,sqrt}=Math;
export const V=(...xs)=>new T.Vector3(...xs), clamp=x=>min(1,max(0,x));
export function ease(a,b,v){let x=clamp((v-a)/(b-a));return x*x*(3-2*x)}
export const pulse=(t,a,b,c,d)=>ease(a,b,t)*(1-ease(c,d,t));
export function group(p,x=0,y=0,z=0){let g=new T.Group;p.add(g);g.position.set(x,y,z);return g}
const sphere=new T.SphereGeometry(1,28,18), low=new T.SphereGeometry(1,12,9), mats=new Map();
export function mat(c){
 if(c?.isMaterial)return c;
 if(!mats.has(c))mats.set(c,new T.MeshStandardMaterial({color:c,roughness:.82}));
 return mats.get(c)
}
export function mesh(p,geo,col,x,y,z){
 let m=new T.Mesh(geo,mat(col));p.add(m);m.position.set(x,y,z);return m
}
export function ball(p,c,x,y,z,a,b=a,d=a,cheap=false){
 let m=mesh(p,cheap?low:sphere,c,x,y,z);m.scale.set(a,b,d);return m
}
export function tapered(p,c,x,y,z,r,R,h,k=16){
 return mesh(p,new T.CylinderGeometry(r,R,h,k),c,x,y,z)
}
const up=V(0,1,0);
export function connect(m,a,b){
 m.position.lerpVectors(a,b,.5);m.scale.y=a.distanceTo(b);
 m.quaternion.setFromUnitVectors(up,b.clone().sub(a).normalize());return m
}
export function rod(p,c,a,b,r,R=r,k=12){return connect(tapered(p,c,0,0,0,R,r,1,k),V(...a),V(...b))}
// Smooth asymmetric loft. Rings describe height, width, depth, forward offset and sideways offset.
function tuft(p,c,x,y,z,rings){
 let pts=[],idx=[],N=24;
 rings.forEach(([h,w,d,f=0,l=0],i)=>{
  for(let j=0;j<N;j++){
   let a=2*PI*j/N;pts.push(l+w*cos(a),h,f+d*sin(a));
   let q=i*N+j,n=i*N+(j+1)%N;if(i)idx.push(q-N,q,n,n,n-N,q-N)
  }
 });
 let g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(pts,3));g.setIndex(idx);g.computeVertexNormals();
 return mesh(p,g,c,x,y,z)
}
const glint=new T.MeshBasicMaterial({color:0xfffcf1});
const gloss=new T.MeshStandardMaterial({color:0x100f20,roughness:.22});
const pupil=new T.MeshStandardMaterial({color:0x0b0d1a,roughness:.17});
export function wolf(parent,adult=false){
 const root=group(parent),body=group(root,0,.87,0),neck=group(body,0,.27,.44),head=group(neck,0,.22,.14);
 const dark=adult?0x5b5053:0x333744,fur=adult?0x968071:0x596174,mid=adult?0xc4a184:0x8993a3,
       white=0xfff2db,ink=0x232332;
 root.scale.setScalar(adult?1.29:1);
 ball(body,fur,0,.04,-.04,.345,.38,.70);
 ball(body,dark,0,.19,-.09,.30,.254,.64);
 ball(body,mid,0,.09,.38,.395,.475,.40);
 ball(body,white,0,.035,.53,.32,.39,.30);
 for(let i=-2;i<=2;i++){
  let pl=tuft(body,white,i*.091,.13,.733-.034*abs(i),[[-.476+abs(i)*.107,.006,.01,.03,.026*i],[-.237+.069*abs(i),.096,.067],[-.11,.135,.095],[.06,.02,.022]]);
  pl.rotation.x=.14;pl.rotation.z=.11*i
 }
 ball(neck,mid,0,0,0,.35,.4,.32);
 const hs=adult?.89:1;head.scale.setScalar(hs);
 ball(head,fur,0,.035,0,.598,.574,.538);
 ball(head,dark,0,.178,-.04,.565,.468,.49);
 const eyes=[],ears=[],brows=[];
 for(let k of [-1,1]){
  let ear=group(head,k*.324,.353,-.09);ears.push([ear,k]);
  tuft(ear,dark,0,0,0,[[-.10,.18,.13],[.07,.241,.16],[.24,.189,.125,.006,.027*k],[.50,.095,.064,0,.069*k],[.632,.033,.031,0,.099*k],[.66,.003,.003,0,.102*k]]);
  tuft(ear,0xb67576,0,0,.02,[[.018,.053,.02,.13],[.105,.16,.045,.104],[.238,.124,.04,.088,.031*k],[.515,.005,.004,.049,.082*k]]);
  for(let j=0;j<3;j++){
   let lock=tuft(head,j===2?white:mid,k*(.425-.017*j),.01-.11*j,.006,[[-.248,.004,.004,.016,k*(.27-.035*j)],[-.18,.09,.115,.05,k*.122],[-.059,.157,.2,.021,k*.025],[.136,.116,.163],[.19,.01,.02]]);
   lock.rotation.x=-.17;
  }
  ball(head,white,.274*k,-.182,.232,.292,.23,.259).rotation.z=.24*k;
  ball(head,mid,.264*k,.121,.244,.282,.281,.219).rotation.z=.33*k;
  let socket=group(head,k*.251,.082,.421);socket.rotation.y=.39*k;
  let eye=group(socket);eyes.push([eye,k]);
  ball(eye,ink,0,.004,0,.167,.208,.091);
  ball(eye,0xfff1d2,0,-.004,.012,.154,.187,.09);
  let iris=group(eye,0,0,0);eye.iris=iris;
  ball(iris,0x693110,-k*.009,0,.058,.135,.178,.073);
  ball(iris,0xff9b19,-k*.009,-.011,.066,.129,.161,.075);
  ball(iris,pupil,-k*.012,.011,.088,.098,.135,.069);
  ball(iris,glint,-.045,.082,.15,.039,.04,.016);
  ball(iris,glint,.045,-.062,.151,.014,.014,.008);
  let brow=group(socket,0,.208,-.003);brows.push([brow,k]);
  ball(brow,ink,0,0,0,.15,.032,.037);
  ball(brow,mid,-.025*k,.028,-.058,.097,.036,.055);
 }
 for(let j=-1;j<2;j++){
  let bang=tuft(head,fur,j*.09,.534,.058,[[0,.14,.143],[.11,.101,.129,-.04],[.20-.04*abs(j),.002,.003,-.147,.081]]);
  bang.rotation.z=-.31*j
 }
 tuft(head,mid,0,0,.43,[[-.115,.171,.127],[.055,.093,.092],[.27,.035,.042,-.036],[.409,.003,.002,-.076]]);
 const jaw=group(head,0,-.21,.375);
 ball(jaw,white,0,-.093,.153,.203,.106,.207);
 ball(jaw,0x401d2b,0,-.041,.155,.199,.092,.209);
 const tongue=ball(jaw,0xe78384,0,-.022,.245,.133,.071,.121);
 ball(head,white,0,-.114,.497,.241,.179,.248);
 for(let k of [-1,1]){
  ball(head,white,.086*k,-.162,.603,.147,.113,.147);
  for(let j=0;j<3;j++)ball(head,0x815b4b,k*(.102+.043*j),-.157+.021*(j%2),.752-.013*j,.009)
 }
 ball(head,gloss,0,-.051,.728,.16,.105,.105);
 ball(head,0x60606a,-.03,.017,.788,.057,.013,.016);
 for(let k of [-1,1])ball(head,0x12101a,.072*k,-.067,.803,.031,.021,.022);
 const tail=group(body,0,.10,-.54);
 tuft(tail,fur,0,0,0,[[-.97,.005,.006,.18],[-.78,.149,.153,.077],[-.5,.196,.215,.01],[-.18,.145,.132],[0,.111,.10]]);
 tuft(tail,white,0,0,0,[[-1.102,.005,.004,.25],[-.89,.122,.131,.142],[-.76,.157,.162,.084],[-.692,.137,.14,.071]]);
 const legs=[];
 for(let f of [-1,1])for(let k of [-1,1]){
  let hip=group(root);
  const h=f>0?.109:.161;
  ball(hip,fur,0,0,0,h+.025,h+.098,h+.055);
  const upper=tapered(root,fur,0,0,0,h,.098,1);
  const shin=tapered(root,mid,0,0,0,.098,.071,1);
  const sock=tapered(root,white,0,0,0,.076,.078,1);
  const knee=ball(root,fur,0,0,0,.103),ankle=ball(root,white,0,0,0,.079);
  let foot=group(root);
  ball(foot,white,0,.02,.031,.119,.087,.156);
  for(let j=-1;j<=1;j++)ball(foot,white,j*.061,.001,.119,.052,.059,.074,true);
  legs.push({f,k,hip,upper,shin,sock,knee,ankle,foot})
 }
 const shadow=ball(root,new T.MeshBasicMaterial({color:0x151422,transparent:true,opacity:.33,depthWrite:false}),0,.006,.03,.46,.012,.98);
 function pose(t,action,mood,u,mouth=0){
  let joy=mood==='joy',sad=mood==='sad',fear=mood==='fear',alert=mood==='alert';
  let run=['run','chase','fall'].includes(action),walking=action==='walk'||action==='climb';
  let move=run||walking, speed=run?(action==='chase'?1.85:2.28):1.15;
  let cyc=t*speed,phase=2*PI*cyc;
  let leap=action==='chase'?.31*pulse(u,.49,.60,.64,.76):0;
  let bounce=run?.098*sin(phase-.8)+leap:walking?.026*sin(2*phase):.016*sin(t*2.85);
  body.position.y=.86+bounce;
  body.rotation.x=run?.118*sin(phase-.4):0;body.rotation.z=walking?.054*sin(phase):0;
  let howl=action==='howl'?pulse(u,.08,.19,.35,.43)+pulse(u,.49,.62,.77,.89):0;
  let wipe=action==='wipe'?pulse(u,.08,.26,.45,.58):0;
  const dip=action==='drink'?.54*pulse(u,.23,.39,.51,.67):0;
  neck.position.y=.27-.33*dip-.10*wipe-.047*(sad?1:0);
  head.rotation.x=(sad?.21:fear?-.078:.026)+.039*cos(t*2.26)+dip-.9*howl+.16*wipe;
  head.rotation.y=.08*sin(t*2.08)+(action==='listen'?-.65*ease(.1,.4,u):action==='chase'?-.25:action==='wipe'?.61*ease(.49,.96,u):0);
  head.rotation.z=(action==='listen'?-.19:joy?.09:.027)*cos(t*1.55)+.16*wipe;
  tail.rotation.x=(joy?1.88:sad?.45:1.03)+.14*sin(t*5);
  tail.rotation.z=(joy?.59:.25)*sin(t*(joy?9:4));
  let blink=1-.968*pow(max(0,cos(2.05*t+.21)),235);
  for(let [m,k] of eyes){
   m.scale.y=max(.032,blink*(1-.9*howl-.89*wipe))*(sad?.86:1);
   m.iris.position.x=.009*sin(2*t)-.008*k;
   m.iris.position.y=sad?-.013:.006*cos(1.4*t)
  }
  for(let [b,k] of brows){
   b.position.y=(fear?.247:.203)+.012*cos(t*3+k);
   b.rotation.z=k*(sad?-.36:fear?-.27:mood==='brave'?.29:joy?-.11:.09)
  }
  for(let [m,k] of ears){
   m.rotation.z=-k*((sad?.66:fear?.46:.134)+.048*sin(4*t+k)+.07*sin(phase)*Number(run));
   m.rotation.x=(run?-.49:sad?-.28:0)+.083*sin(t*4+k)+.23*pow(max(0,sin(t*3+k)),8)
  }
  tongue.visible=joy||run||mouth>.21; jaw.position.y=-.21+(joy||run||howl||mouth?0:.059);jaw.rotation.x=.035+(joy?.116:0)+.16*Number(run)+.05*sin(t*8)*Number(run)+.53*howl+.67*mouth;
  for(let {f,k,hip,upper,shin,sock,knee,ankle,foot} of legs){
   let x=k*.222,z=f*.414;
   const top=V(x,body.position.y-.067,z);hip.position.copy(top);
   let step=(cyc+(run?(f===1?0:.45)+.072*k:(k>0?.5:0)+(f>0?.75:0))+1)%1;
   let duty=run?.36:.61, swing=max(0,(step-duty)/(1-duty)),reach=run?.371:.253;
   let stride=step<duty?1-2*step/duty:-cos(swing*PI);
   let lift=move?(run?.301:.147)*sin(PI*swing):0;
   let paw=V(x,.075+lift+leap,z+(move?reach*stride:.045*k*f));
   if(f===1&&k===-1)paw.lerp(V(-.055,1.027,1.146),wipe);
   foot.position.copy(paw);foot.rotation.x=.49*sin(swing*2*PI)*Number(move)-.79*wipe*Number(f===1&&k===-1);
   let heel=paw.clone().add(V(0,.16,-.027-(f<0?.16:0)-lift*.17));
   let delta=heel.clone().sub(top);
   let bend=sqrt(max(.004,.315**2-delta.lengthSq()*.25));
   let joint=top.clone().lerp(heel,.5).addScaledVector(V(0,-delta.z,delta.y).normalize(),bend*f);
   knee.position.copy(joint);ankle.position.copy(heel);
   connect(upper,top,joint);connect(shin,joint,heel);connect(sock,heel,paw)
  }
 }
 return {root,body,head,pose,shadow}
}
export function raven(p){
 const root=group(p);ball(root,0x171932,0,.13,0,.39,.52,.39);
 ball(root,0x22203a,0,.56,.01,.46,.426,.413);
 for(let k of [-1,1]){
  ball(root,0x393360,.194*k,.593,.316,.163,.146,.092);
  ball(root,gloss,.194*k,.593,.35,.129,.122,.098);
  ball(root,glint,.194*k-.037,.644,.434,.025);
  ball(root,glint,.194*k+.029,.564,.444,.009);
  ball(root,0x2b2852,.315*k,.09,.007,.178,.415,.28).rotation.z=k*.15;
  for(let j=0;j<4;j++)ball(root,j%2?0x354084:0x191e48,.396*k,.13-j*.106,.11,.097,.154,.135).rotation.z=k*.35
 }
 rod(root,0x141526,[0,.503,.302],[0,.419,.74],.128,.016);
 return root
}
