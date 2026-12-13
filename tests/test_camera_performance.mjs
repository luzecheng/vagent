import test from 'node:test';
import assert from 'node:assert/strict';
import { cameraBeat, expression } from '../three_robot/engine/performance.js';

const stage = {prof:0,dir:1,rx:.3,cx:.17};
const shot = (move) => ({
  start:0,end:5,hand_side:1,
  performance:{move,focus:'establish',track_walk:true,accent:2.5,glance:2.5,emotion:'curious'},
});
const sample = (move,t=2.5,st=stage,motion=1) => cameraBeat(shot(move),t,st,10,0,motion,0);

test('moves, follow, focus and motion scaling', () => {
  assert.ok(sample('push').z<0 && sample('pull').z>0);
  assert.ok(sample('truck').x>0);
  assert.ok(sample('pan',1.5).pan*sample('pan',3.5).pan<0);
  assert.ok(sample('push',2.5,{...stage,prof:1}).pan>0);
  assert.ok(sample('push',.1).focus>sample('push',2).focus);
  assert.deepEqual(sample('truck',1,stage,0),{x:0,y:0,z:0,pan:0,focus:0});
  for (const move of ['push','pull','pan','truck']) {
    for (const time of [0,5]) assert.equal(Math.abs(sample(move,time).z),0);
  }
});

test('eyes lead the head, semantic gestures take priority, and scrubbing is stable',()=>{
  const face=(t,weight=0)=>expression(shot('push'),t,{speaking:1},1,weight);
  const a=face(2.41);
  assert.ok(a.x>face(2.41,1).x && a.tilt<face(2.58).tilt);
  face(4);
  assert.deepEqual(face(2.41),a);
});
