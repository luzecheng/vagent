// Evaluate at absolute time. No frame history: seeking and sharded renders must agree.
const clamp = x=>Math.min(1,Math.max(0,x));
function ease(a,b,x) {
  const u=clamp((x-a)/(b-a));
  return u*u*u*(10+u*(6*u-15));
}
function pulse(dt,rise,fall) {
  return ease(-rise,0,dt)*(1-ease(0,fall,dt));
}

export function expression(shot,t,sp,still,semanticWeight) {
  const p=shot.performance;
  const a=t-shot.start, b=shot.end-t;
  const weight=still*ease(0,.36,a)*ease(0,.32,b);
  const side=shot.hand_side || 1;
  const dt=t-p.accent;
  const curious=p.emotion==='curious', warm=p.emotion==='warm';
  const thought=curious || p.emotion==='contrast';
  // Shift attention ahead of the head. Brief fixations, then return to the listener.
  const eyeBeat=pulse(t-p.glance+.09,.14,.69);
  const glance=weight*(1-semanticWeight)*eyeBeat;
  const tilt=weight*(1-semanticWeight)*pulse(t-p.glance-.08,.29,.87);
  const beat=weight*pulse(dt,.26,.49);
  const rise=weight*pulse(dt+.11,.21,.66);
  const phrase=1.57*t+.29*Math.sin(.74*t);
  return {
    breath:Math.sin(phrase+.26*Math.sin(phrase))*(1-.23*sp.speaking)+.18*rise,
    shift:.64*Math.sin(.79*t)+side*(.21*weight+.14*beat),
    x:side*(thought?.31:.13)*glance+.028*Math.sin(3.24*t)*still,
    y:(p.focus==='reveal'?.45:curious?.19:-.09)*glance,
    tilt:side*tilt*(thought?.086:.037),
    nod:.047*beat-.023*rise,
    left:rise*(curious?.48:.19),right:rise*(curious?.19:.23),
    smile:warm?weight*(.48+.46*beat):.2*beat,
    squint:weight*(p.emotion==='tense'?.16:.066)*pulse(dt-.12,.19,.47),
    weight,dt,side,
  };
}

export function articulate(rig,face,t,sp,semanticWeight) {
  // Shoulder leads, then elbow, wrist and progressively the outer fingers.
  const w=face.weight*(1-.78*semanticWeight);
  for (const [arm,sign] of [[rig.armL,1],[rig.armR,-1]]) {
    const gain=w*(face.side===sign?1:.38);
    const d=face.dt;
    arm.shoulder.rotation.x-=gain*.105*pulse(d+.14,.28,.52);
    arm.elbow.rotation.x-=gain*.16*pulse(d+.04,.22,.51);
    arm.wrist.rotation.y+=sign*gain*(.18*pulse(d-.06,.26,.48)+.045*Math.sin(t*2.4));
    arm.wrist.rotation.z+=sign*gain*.125*pulse(d-.11,.2,.56);
    arm.fingers.rotation.x+=gain*.14*pulse(d-.16,.22,.47);
    if(arm.thumb) arm.thumb.rotation.z=sign*(-.58-.17*gain*pulse(d-.08,.24,.44));
    for(const [j,f] of (arm.digits || []).entries()) {
      const open=pulse(d-.10-j*.045,.27,.56);
      f.rotation.x=-w*(.055+.074*j)*(1-open)+.05*gain*sp.mouth;
      f.rotation.z=sign*(j-1)*gain*.093*open;
    }
  }
}

export function cameraBeat(shot,t,st,depth,zoom,motion,protectedArea) {
  const p=shot.performance;
  if(!p || !motion) return {x:0,y:0,z:0,pan:0,focus:0};
  const span=Math.max(.01,shot.end-shot.start), u=clamp((t-shot.start)/span);
  const strength=motion*clamp(span/3)*(1-.62*protectedArea);
  const arc=16*u*u*(1-u)*(1-u);
  const left=shot.hand_side || 1;
  const envelope=strength*arc;
  const lateral=Math.min(1,depth/9)*envelope*left;
  const track=(p.track_walk||p.move==='follow')?st.prof:0;
  const settled=1-track;
  let x=0,pan=0,z=0,y=0,focus=0;
  if(p.move==='push'||p.move==='pull'){
    z=depth*envelope*(p.move==='push'?-.105:.083)*settled;
    y=z*.07;
  } else if(p.move==='pan'){
    pan=.34*lateral*(1-2*ease(.25,.8,u));
    x=-.18*lateral;
  } else if(p.move==='truck'){
    x=.97*lateral;
    pan=-.115*lateral;
  }
  // Track the actual stage displacement and leave look-room in the travel direction.
  x+=track*strength*st.dir*.43;
  pan+=track*strength*(.32*(st.rx-st.cx)+st.dir*.16);
  if(p.focus==='establish') focus=(1-ease(.02,Math.min(1.65,span*.6),t-shot.start))*3.9;
  if(p.focus==='reveal') focus=arc*pulse(t-p.glance-.14,.52,1.15)*3.4;
  if(p.focus==='panel') focus=arc*.62;
  return {x,y,z,pan,focus:focus*strength*(1-zoom)};
}
