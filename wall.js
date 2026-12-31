'use strict';
let screens=[],activeScreen='',viewPhase='',wallMode=false,playingRequest=false;
function screenData(){
 const s=screens.find(x=>x.device===$('screen').value);
 if(!s)throw Error('Choose a connected display.');
 return {device:s.device,name:s.name};
}
async function refreshScreens(){
 try{
  const r=await api('screens');
  screens=r.screens;activeScreen=r.selected||'';
  $('screen').replaceChildren(new Option('Choose a screen',''));
  for(const s of screens)$('screen').add(new Option(s.device.split('DISPLAY').pop()+' · '+s.name+' · '+s.width+' × '+s.height+' @ '+s.hz.toFixed(2)+' Hz',s.device));
  $('screen').value=activeScreen;
  $('screenError').textContent=activeScreen?'':'Select an extended Windows display.';
 }catch(e){$('screenError').textContent=e.message}
}
$('screen').onchange=async()=>{
 try{await api('screen',screenData());await refreshScreens()}catch(e){$('screenError').textContent=e.message;$('screen').value=activeScreen}
};
$('refreshScreens').onclick=refreshScreens;
$('cueScreen').onclick=()=>{try{add({type:'screen',...screenData()})}catch(e){$('screenError').textContent=e.message}};
const urls=new Map(),fetching=new Set(),pendingPosters=[];
let posterEpoch=0;
function clearArt(){
 posterEpoch++;
 for(const url of urls.values())if(url)URL.revokeObjectURL(url);
 urls.clear();pendingPosters.length=0;observer.disconnect();
 if($('detail').open)$('detail').close();
}
function flushArt(){
 while(fetching.size<4&&pendingPosters.length){
  const [tile,id,mode,epoch]=pendingPosters.shift();
  if(!tile.isConnected||epoch!==posterEpoch)continue;
  const key=epoch+'-'+id;
  if(fetching.has(key))continue
  if(urls.has(id)){if(urls.get(id))tile.append(Object.assign(new Image(),{src:urls.get(id),alt:''}));continue}
  fetching.add(key);
  fetch('/api/poster',{method:'POST',headers:{'X-Cinema-Token':token,'Content-Type':'application/json'},body:JSON.stringify({id,audience:mode})})
   .then(r=>r.ok?r.blob():null).then(blob=>{
    if(epoch!==posterEpoch)return;
    const url=blob?URL.createObjectURL(blob):null;if(!url&&Number(tile.dataset.tries||0)<3){
      tile.dataset.tries=String(Number(tile.dataset.tries||0)+1);
      setTimeout(()=>{if(epoch===posterEpoch&&tile.isConnected){pendingPosters.push([tile,id,mode,epoch]);flushArt()}},3500);return
    }
    urls.set(id,url);
    const current=[...$('results').children].find(b=>b.dataset.id===id)?.firstElementChild;
    if(current&&url&&!current.querySelector('img'))current.append(Object.assign(new Image(),{src:url,alt:''}));
   }).catch(()=>{}).finally(()=>{fetching.delete(key);flushArt()});
 }
}
const observer=new IntersectionObserver(entries=>{
 for(const x of entries)if(x.isIntersecting){
  observer.unobserve(x.target);
  pendingPosters.push([x.target,x.target.dataset.art,audience,posterEpoch])
 }
 flushArt()
},{rootMargin:'240px'});
function decorate(b,r){
 const tile=node('span',undefined,'cover');
 tile.style.setProperty('--h',String([...r.title].reduce((a,c)=>(a*31+c.codePointAt(0))%360,0)));
 tile.append(node('span',r.title.slice(0,1),'letter'),node('span',r.title,'fallback'));
 b.prepend(tile);b.setAttribute('aria-label',[r.title,r.kind,r.dimension,r.size,r.colour].join(' · '));
 if(r.poster){tile.dataset.art=r.id;observer.observe(tile)}
 const info=()=>{$('wallTitle').textContent=r.title;$('wallInfo').textContent=[r.year,r.rating,r.kind,r.edition,r.layout,r.size,r.colour,r.audio[0]?.format].filter(Boolean).join('   ·   ')};
 b.onfocus=b.onmouseenter=info;
 const select=b.onclick;
 b.onclick=()=>{select();info();if(wallMode)details(r)};
}
let detailVersion=0,images=[];
function releaseImages(){
 ++detailVersion;
 for(const u of images)URL.revokeObjectURL(u);
 images=[];$('scene').style.backgroundImage='';$('gallery').replaceChildren();$('matches').replaceChildren();
 $('cast').textContent='';$('artNote').textContent='';$('artTools').open=false;
}
$('detail').onclose=releaseImages;
async function picture(op,index,version){
 const response=await fetch('/api/artwork',{method:'POST',headers:{'X-Cinema-Token':token,'Content-Type':'application/json'},body:JSON.stringify({id:chosen.id,audience,op,index})});
 if(!response.ok)return;
 const blob=await response.blob();
 if(version!==detailVersion)return;
 const url=URL.createObjectURL(blob);images.push(url);return url
}
async function art(op,args={},attempt=0){
 const version=detailVersion,id=chosen.id;
 try{
  $('artNote').textContent='Loading…';
  const d=await api('artwork',{op,id,audience,...args});
  if(version!==detailVersion||!d)return;
  $('artNote').textContent=d.message||'';
  if(d.matches){
   $('artTools').open=true;
   $('matches').replaceChildren();
   if(!d.matches.length)$('artNote').textContent='No matches. Try another title.';
   for(const hit of d.matches){
    const b=node('button',hit.title+' · '+hit.year);
    b.onclick=()=>art('match',{mid:hit.id});$('matches').append(b)
   }
  }
  if(op==='search')return;
  if(op==='match'||op==='choose'){
   if(op==='match'&&d.title)for(const item of films)if((item.group||item.id)===(chosen.group||chosen.id))item.title=d.title;
   $('matches').replaceChildren();$('artNote').textContent='Saved locally';
   for(const r of films.filter(x=>(x.group||x.id)===(chosen.group||chosen.id))){
    if(urls.get(r.id))URL.revokeObjectURL(urls.get(r.id));urls.delete(r.id)
   }
   showFilms()
  }
  if(d.title)$('detailTitle').textContent=d.title;
  $('cast').textContent=[d.year,d.runtime&&d.runtime+' min',d.cert&&'UK '+d.cert,d.cast?.join(', ')].filter(Boolean).join('   ·   ');
  $('detailPlot').textContent=chosen.plot||d.plot||'';
  if(d.fanart)picture('backdrop',0,version).then(u=>{if(u&&version===detailVersion)$('scene').style.backgroundImage='url("'+u+'")'}).catch(()=>{});
  if(audience==='adult'){
   $('gallery').replaceChildren();
   (d.choices||[]).forEach((_,i)=>{
    const b=node('button','Poster '+(i+1));b.onclick=()=>art('choose',{index:i});
    b.setAttribute('aria-label','Use poster '+(i+1));$('gallery').append(b)
   });
   if($('artTools').open)loadThumbs()
  }
 }catch(e){
  if(version!==detailVersion)return;
  $('artNote').textContent=e.message;
  if(e.message==='Artwork loading'&&attempt<6)setTimeout(()=>{if(version===detailVersion)art(op,args,attempt+1)},1500)
 }
}
async function loadThumbs(){
 const v=detailVersion;
 for(const [i,b] of [...$('gallery').children].entries()){
  if(v!==detailVersion||!$('artTools').open)return;
  if(b.dataset.busy)continue;
  b.dataset.busy='1';
  const u=await picture('thumb',i,v).catch(()=>null);
  if(u&&v===detailVersion){b.textContent='';b.append(Object.assign(new Image(),{src:u,alt:'Poster '+(i+1)}))}
 }
}
$('artTools').ontoggle=()=>{if($('artTools').open)loadThumbs()};
$('findArt').onclick=()=>art('search',{title:$('artTitle').value});
function selectEdition(r){
 $('manualDisplay').checked=false;
 chosen=r;filmControls();$('editionPick').value=r.id;
 $('detailInfo').textContent=[r.rating,r.kind,r.edition,r.cut,r.size,r.layout,r.colour,...new Set(r.audio.map(t=>t.format+' '+t.channels))].filter(Boolean).join(' · ');
 $('detailFile').textContent=r.file;$('detailError').textContent=r.status||'';
 $('playNow').disabled=!!r.status;
}
function cycleEdition(step){
 const list=films.filter(x=>matchesFilm(x)&&(x.group||x.id)===(chosen.group||chosen.id));
 const r=list[(list.findIndex(x=>x.id===chosen.id)+step+list.length)%list.length];
 if(r)selectEdition(r)
}
$('editionPick').onchange=()=>selectEdition(films.find(r=>r.id===$('editionPick').value));
function details(r){
 if(busy||!online)return;
 releaseImages();
 $('detailTitle').textContent=r.title;$('detailPlot').textContent=r.plot||'';
 $('artTools').hidden=audience!=='adult';$('artTitle').value=r.title;
 const list=films.filter(x=>matchesFilm(x)&&(x.group||x.id)===(r.group||r.id));
 $('editionPick').replaceChildren();
 for(const x of list)$('editionPick').add(new Option([x.kind,x.edition,x.dimension,x.size,x.colour,x.file].filter(Boolean).join(' · '),x.id));
 $('pickLabel').hidden=list.length<2;
 selectEdition(r);$('detail').showModal();$('playNow').focus();art('details')
}
$('backWall').onclick=()=>$('detail').close();
$('playNow').onclick=async()=>{
 if(!chosen||busy||playingRequest)return;
 playingRequest=true;$('playNow').disabled=true;$('detailError').textContent='Checking screen and edition…';
 try{
  await api('direct',{id:chosen.id,...($('manualDisplay').checked?{manualDisplay:true}:{})});
  $('detail').close();await updateState()
 }catch(e){$('detailError').textContent=e.message}
 finally{playingRequest=false;$('playNow').disabled=false}
};
function wallState(state){
 viewPhase=state.phase;
 if(state.screen&&screens.some(s=>s.device===state.screen))$('screen').value=state.screen;
 else if(!busy&&activeScreen)$('screen').value=activeScreen;
 for(const id of ['screen','cueScreen','refreshScreens'])$(id).disabled=busy;
 $('wallMessage').textContent=(busy||state.phase==='preflight_failed')?state.message:(state.phase==='finished'?'Playback finished':'');
 $('confirmNow').hidden=state.phase!=='confirm_feature';
 $('wallStop').hidden=!busy;
 $('wallPause').hidden=!['playing','paused','feature'].includes(state.phase);
 if(busy&&$('detail').open)$('detail').close();
}
$('confirmNow').onclick=()=>command('continue');
$('wallStop').onclick=()=>command('stop');
$('wallPause').onclick=()=>command('pause');
function focusPoster(){($('results').querySelector('[aria-pressed=true]')||$('results').firstElementChild||$('filters')).focus()}
function switchWall(on){
 wallMode=on;showFilms();document.body.classList.toggle('wall',on);document.body.classList.remove('filters');
 window.scrollTo(0,0);
 if(on){
  document.documentElement.requestFullscreen?.().catch(()=>{});
  if(!films.length)document.body.classList.add('filters');
  focusPoster()
 }else{
  if(document.fullscreenElement)document.exitFullscreen().catch(()=>{});
  $('enterWall').focus()
 }
}
$('enterWall').onclick=()=>switchWall(true);
$('exitWall').onclick=()=>switchWall(false);
$('filters').onclick=()=>{
 if(document.body.classList.toggle('filters')){$('searchFilm').focus();window.scrollTo(0,0)}else focusPoster()
};
function navigate(key){
 if(!wallMode)return;
 if($('detail').open){
  if(key==='Back')$('detail').close();
  if(key==='OK')document.activeElement.click();
  if(key==='ArrowUp'||key==='ArrowDown')cycleEdition(key==='ArrowUp'?-1:1);
  if(key==='ArrowLeft'||key==='ArrowRight')$(document.activeElement===$('playNow')?'backWall':'playNow').focus();
  return
 }
 if(key==='Back'){
  if(document.body.classList.contains('filters')){$('filters').click();return}
  switchWall(false);return
 }
 if(key==='Menu'){$('filters').click();return}
 if(busy){
  if(key==='OK'&&viewPhase==='confirm_feature')$('confirmNow').click();
  if(key==='Pause'&&!$('wallPause').hidden)$('wallPause').click();
  return
 }
 const list=[...$('results').children],index=list.indexOf(document.activeElement);
 if(!list.length)return;
 if(index<0){focusPoster();return}
 if(key==='OK'){list[index].click();return}
 const cols=getComputedStyle($('results')).gridTemplateColumns.split(' ').length;
 const shift={ArrowLeft:-1,ArrowRight:1,ArrowUp:-cols,ArrowDown:cols}[key];
 if(shift)list[Math.max(0,Math.min(list.length-1,index+shift))].focus()
}
document.addEventListener('keydown',e=>{
 if(!wallMode)return;
 if(e.key==='Escape'){e.preventDefault();navigate('Back');return}
 if(e.target.matches('input,select,textarea')){if(e.key==='Enter'&&e.target.id==='searchFilm'){e.preventDefault();focusPoster()}return}
 if($('detail').open&&['ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();navigate(e.key);return}
 if(e.key==='Enter'&&e.repeat){e.preventDefault();return}
 if(e.key.startsWith('Arrow')||e.key==='/'){e.preventDefault();navigate(e.key==='/'?'Menu':e.key)}
 else if(e.key==='Enter'&&viewPhase==='confirm_feature'&&e.target!==$('wallStop')){e.preventDefault();navigate('OK')}
});
let held='',nextRepeat=0;
function gamepad(now){
 requestAnimationFrame(gamepad);
 if(!wallMode||document.hidden||!document.hasFocus())return;
 let pad;
 try{pad=[...(navigator.getGamepads?.()||[])].find(Boolean)}catch{return}
 if(!pad)return;
 const down=i=>pad.buttons[i]?.pressed;
 const key=down(0)?'OK':down(1)?'Back':down(3)?'Menu':down(9)?'Pause':down(12)||pad.axes[1]<-.6?'ArrowUp':down(13)||pad.axes[1]>.6?'ArrowDown':down(14)||pad.axes[0]<-.6?'ArrowLeft':down(15)||pad.axes[0]>.6?'ArrowRight':'';
 if(key&&(key!==held||(key.startsWith('Arrow')&&now>nextRepeat))){navigate(key);nextRepeat=now+(key===held?145:400)}
 held=key
}
requestAnimationFrame(gamepad);
refreshScreens();
