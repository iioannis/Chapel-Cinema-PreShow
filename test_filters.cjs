const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/index.html','utf8');
class Element {
 constructor(){this.style={setProperty(){}};this.classList={add(){},remove(){},toggle(){},contains(){return false}};this.value='';this.dataset={};this.children=[];this.options=[]}
 append(...nodes){this.children.push(...nodes)}
 replaceChildren(){this.children=[]}
 setAttribute(k,v){this[k]=v}
 prepend(n){this.children.unshift(n)}
 focus(){context.document.activeElement=this;this.onfocus?.()}
 click(){return this.onclick?.()}
 querySelector(){return null}
 get firstElementChild(){return this.children[0]}
 showModal(){this.open=true}
 close(){this.open=false}
 add(option){this.options.push(option)}
}
const els=Object.fromEntries([...html.matchAll(/ id="(.*?)"/g)].map(m=>[m[1],new Element()]));
const rows=[['HDR10','3D',[['TrueHD · Atmos','7.1'],['DTS','5.1']]],['Dolby Vision','2D',[['DTS:X','7.1']]],['SDR','2D',[]]].map(([colour,dimension,tracks],i)=>({colour,dimension,title:'Film '+i,id:String(i),kind:'Mastered',size:'4K',file:'film.mkv',audio:tracks.map(([format,channels])=>({format,channels}))}));
const storage={getItem:()=>null,setItem(){}};
const sent=[];let pad={axes:[0,0],buttons:[]};const context={document:{hasFocus:()=>true,body:new Element(),documentElement:{},addEventListener(){},getElementById:k=>els[k],createElement:()=>new Element(),querySelectorAll:()=>[]},URLSearchParams,Option:class{constructor(t,v){this.value=v}},history:{replaceState(){}},location:{hostname:'localhost',hash:''},sessionStorage:storage,localStorage:storage,setTimeout(){},clearTimeout(){},fetch:async(url,request)=>{
 if(url==='/api/direct')sent.push(JSON.parse(request.body));
 const kids=request.body&&JSON.parse(request.body).audience==='kids';
 return {ok:true,json:async()=>({'/api/screens':{selected:'X',screens:[{device:'X',name:'Altitude',hz:60}]},'/api/features':{editions:kids?[]:rows,viewer:kids?'Genevieve':'Ioannis',unlocked:true,expires:100},'/api/state':{log:[],phase:'idle',adultUnlocked:true},'/api/catalog':{videos:['clip.mp4'],bindings:{trinnov:{},xbox:{}}},'/api/presets':{}}[url])}
}};
Object.assign(context,{window:{scrollTo(){}},navigator:{getGamepads:()=>[pad]},requestAnimationFrame(){},getComputedStyle:()=>({gridTemplateColumns:'100px 100px'}),IntersectionObserver:class{disconnect(){} observe(){}}});
vm.createContext(context);
for(const script of [html.split('<script>')[1].split('</script>')[0],fs.readFileSync(__dirname+'/wall.js','utf8'),html.split('<script>')[2].split('</script>')[0]])vm.runInContext(script,context);
setImmediate(async()=>{
 const count=n=>assert.equal(els.results.children.length,n,els.access.textContent);
 const filter=(id,v,n)=>{els[id].value=v;els[id].oninput();count(n)};
 count(3);
 els.enterWall.click();assert.equal(context.document.activeElement,els.results.children[0]);
 pad.axes[0]=1;context.gamepad(1);assert.equal(context.document.activeElement,els.results.children[1]);
 pad.axes[0]=0;pad.buttons[0]={pressed:true};context.gamepad(10);assert(els.detail.open);
 await els.playNow.click();assert.deepEqual(sent,[{id:'1'}]);assert(!els.detail.open);
 els.exitWall.click();assert.equal(els.order.children.length,0);
 rows[0].group=rows[1].group='same';
 els.enterWall.click();count(2);els.results.children[0].click();
 context.navigate('ArrowDown');assert.equal(els.editionPick.value,'0');
 await els.playNow.click();assert.deepEqual(sent.at(-1),{id:'0'});
 els.exitWall.click();count(3);
 filter('rangeFilm','HDR',2);filter('dimFilm','3D',1);filter('sizeFilm','1080p',0);filter('sizeFilm','4K',1);
 filter('audioFilm','Atmos',1);filter('channelsFilm','5.1',0);filter('channelsFilm','7.1',1);
 els.results.children[0].onclick();els.append.onclick();assert.equal(els.order.children.length,1);
 els.resetFilm.onclick();count(3);filter('audioFilm','DTS:X',1);filter('rangeFilm','Dolby Vision',1);
 els.resetFilm.onclick();await els.kids.onclick();count(0);assert.equal(els.library.children.length,1);
 console.log('Film filters, track matching, selection, audience and preview separation passed');
});
