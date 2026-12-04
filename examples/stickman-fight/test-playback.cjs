/* Headless regression test for examples/stickman-fight/index.html
   Boots the page script against a real canvas, exercises playback,
   and asserts frames are actually painted. */
const fs=require('fs');
const { createCanvas } = require('@napi-rs/canvas');
const html=fs.readFileSync(__dirname+'/index.html','utf8');
let js=html.match(/<script>([\s\S]*)<\/script>/)[1];
js += '\nglobalThis.__S=()=>({offset,playing,raf,mode,label:playBtn.textContent});';

const els={}, listeners={};
const filmCv=createCanvas(1280,720);
const fctx=filmCv.getContext('2d');
function mk(id){const cv=(id==='film')?filmCv:createCanvas(8,8);
  return {id,textContent:'',style:{},width:cv.width,height:cv.height,paused:true,currentTime:0,
    classList:{set:new Set(),toggle(c,on){on?this.set.add(c):this.set.delete(c)},add(c){this.set.add(c)},remove(c){this.set.delete(c)},contains(c){return this.set.has(c)}},
    addEventListener(t,f){(listeners[id]||={})[t]=f},getContext:()=>cv.getContext('2d'),
    getBoundingClientRect:()=>({left:0,top:0,width:300,height:3}),
    play(){this.paused=false;return Promise.resolve()},pause(){this.paused=true},
    click(){const f=(listeners[id]||{}).click;if(f)f({currentTarget:this,clientX:0,preventDefault(){}})}};}
global.document={getElementById:id=>els[id]||=mk(id),querySelector:()=>mk('q'),createElement:()=>{const c=createCanvas(1680,920);c._c=c;return c}};
global.matchMedia=()=>({matches:false});
let now=1000; global.performance={now:()=>now};
let raf=[]; global.requestAnimationFrame=cb=>{raf.push(cb);return raf.length}; global.cancelAnimationFrame=()=>{raf=[]};
global.window=global; global.addEventListener=()=>{};

let fails=[];
const check=(name,cond,extra='')=>{ console.log((cond?'PASS  ':'FAIL  ')+name+(extra?'  ['+extra+']':'')); if(!cond) fails.push(name); };

try { new Function(js)(); check('boots without throwing', true); }
catch(e){ check('boots without throwing', false, e.message); process.exit(1); }

function painted(){
  const d=fctx.getImageData(0,0,1280,720).data;
  let n=0; for(let i=0;i<d.length;i+=4) if(d[i]||d[i+1]||d[i+2]) n++;
  return n/(d.length/4);
}
function drive(n){ for(let f=0;f<n;f++){ const cbs=raf.slice(); raf=[]; if(!cbs.length) return false; for(const cb of cbs) cb(now+=33);} return true; }

check('starts paused', els['play'].textContent==='Play', els['play'].textContent);
check('first frame is painted', painted()>0.5, (painted()*100).toFixed(1)+'%');
check('no runaway loop at boot', raf.length===0);

els['play'].click();
check('Play -> Pause label', els['play'].textContent==='Pause');
check('Play queues a frame', raf.length===1);
drive(20);
const mid = els['clock'].textContent;
check('time advances while playing', mid!=='00:08 / 01:00', mid);
check('progress bar moves', parseFloat(els['prog'].style.width)>10, els['prog'].style.width);

els['play'].click();
check('Pause -> Play label', els['play'].textContent==='Play');
const held = els['clock'].textContent;
drive(5);
check('time frozen while paused', els['clock'].textContent===held, els['clock'].textContent);

const pctAtPause = parseFloat(els['prog'].style.width);
els['play'].click(); drive(30);     // ~1s further
const pctAfter = parseFloat(els['prog'].style.width);
check('resume continues from the pause point',
      pctAfter > pctAtPause && pctAfter < pctAtPause + 12,
      pctAtPause.toFixed(1)+'% -> '+pctAfter.toFixed(1)+'%');

// restart while paused -> stays paused
if (globalThis.__S().playing) els['play'].click();
check('paused before restart', !globalThis.__S().playing);
els['restart'].click();
check('restart rewinds', els['clock'].textContent==='00:00 / 01:00', els['clock'].textContent);
check('restart keeps paused state', !globalThis.__S().playing, 'playing='+globalThis.__S().playing);
check('restart label reads Play', els['play'].textContent==='Play', els['play'].textContent);

// scrub
(listeners['q']||{}).click({currentTarget:{getBoundingClientRect:()=>({left:0,width:300})}, clientX:150});
check('scrub jumps to ~50%', els['clock'].textContent.startsWith('00:30'), els['clock'].textContent);

// film mode toggles cleanly
els['mode-video'].click();
check('Film mode pauses canvas', els['play'].textContent==='Play');
els['mode-live'].click();
check('Live mode restores canvas', els['play'].textContent==='Pause' || raf.length>0);

console.log(fails.length? '\n'+fails.length+' FAILURE(S)':' \nall checks passed');
process.exit(fails.length?1:0);
