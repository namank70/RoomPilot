// Isolated local-only visual check; never uses the user's browser profile.
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
const root=process.cwd();
await mkdir(path.join(root,'var','browser-check'),{recursive:true});
const chrome=spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',[
  '--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check','--no-sandbox',
  '--remote-debugging-port=9237','--remote-allow-origins=http://localhost:9237',
  '--user-data-dir='+path.join(root,'var','browser-check'),'about:blank'
],{windowsHide:true,stdio:['ignore','ignore','pipe']});
let diagnostics='';chrome.stderr.on('data',chunk=>{diagnostics+=chunk.toString();});
let socket, closeBrowser;
try {
  let pages;
  for(let i=0;i<45;i++){
    try{pages=await(await fetch('http://127.0.0.1:9237/json')).json();break;}catch{await new Promise(r=>setTimeout(r,250));}
  }
  if(!pages)throw new Error('Isolated browser did not start. '+diagnostics.slice(-1600));
  const page=pages.find(p=>p.type==='page');
  socket=new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
  let id=0;const pending=new Map();const errors=[];
  socket.onmessage=event=>{const packet=JSON.parse(event.data);if(packet.id){const promise=pending.get(packet.id);pending.delete(packet.id);packet.error?promise.reject(new Error(packet.error.message)):promise.resolve(packet.result);}else if(packet.method==='Runtime.exceptionThrown')errors.push(packet.params.exceptionDetails.text);};
  const call=(method,params={})=>new Promise((resolve,reject)=>{const key=++id;pending.set(key,{resolve,reject});socket.send(JSON.stringify({id:key,method,params}));});
  closeBrowser=()=>call('Browser.close');
  await call('Page.enable');await call('Runtime.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:1440,height:1250,deviceScaleFactor:1,mobile:false});
  await call('Page.navigate',{url:'http://127.0.0.1:8765/'});
  for(let i=0;i<25;i++){
    await new Promise(r=>setTimeout(r,200));
    const ready=await call('Runtime.evaluate',{expression:'document.querySelectorAll(".team-node").length',returnByValue:true});
    if(ready.result.value===9)break;
  }
  const state=await call('Runtime.evaluate',{expression:'JSON.stringify({title:document.title,team:document.querySelectorAll(".team-node").length,styles:document.querySelectorAll(".style-option").length,width:document.documentElement.scrollWidth,viewport:innerWidth})',returnByValue:true});
  const view=JSON.parse(state.result.value);
  if(view.team!==9||view.styles!==4||view.width>view.viewport)throw new Error('Desktop layout check failed: '+JSON.stringify(view)+' '+errors.join(','));
  const clicked=await call('Runtime.evaluate',{expression:"document.querySelectorAll('.style-option')[1].click()"});
  const pressed=await call('Runtime.evaluate',{expression:"document.querySelectorAll('.style-option')[1].getAttribute('aria-pressed')",returnByValue:true});
  if(pressed.result.value!=='true')throw new Error('Style selection did not update. '+JSON.stringify({pressed,clicked,errors}));
  const shot=await call('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
  await writeFile(path.join(root,'var','studio-review.png'),Buffer.from(shot.data,'base64'));
  await call('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await new Promise(r=>setTimeout(r,250));
  const mobile=await call('Runtime.evaluate',{expression:'JSON.stringify({width:document.documentElement.scrollWidth,viewport:innerWidth})',returnByValue:true});
  const mobileView=JSON.parse(mobile.result.value);if(mobileView.width>mobileView.viewport)throw new Error('Mobile content overflows.');
  if(errors.length)throw new Error('Browser runtime errors: '+errors.join(', '));
  console.log('Browser checks passed: desktop, mobile, nine roles, style interaction, no runtime errors.');
}finally{if(closeBrowser){try{await Promise.race([closeBrowser(),new Promise(resolve=>setTimeout(resolve,800))]);}catch{}}if(socket)socket.close();chrome.kill();}
