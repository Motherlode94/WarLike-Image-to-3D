const $=id=>document.getElementById(id);
let token='', sourceUrl=null, meshUrl=null, current=null, vertices=[], angle=.6, pitch=.3, zoom=1;
const canvas=$('preview'),ctx=canvas.getContext('2d');
function render(){
 ctx.fillStyle='#111923';ctx.fillRect(0,0,canvas.width,canvas.height);
 if(!vertices.length)return;
 const cy=Math.cos(angle),sy=Math.sin(angle),cp=Math.cos(pitch),sp=Math.sin(pitch),s=Math.min(canvas.width,canvas.height)*.38*zoom;
 ctx.fillStyle='#8cc6fa';
 for(let i=0;i<vertices.length;i+=3){const x=vertices[i],y=vertices[i+1],z=vertices[i+2],a=x*cy-z*sy,b=x*sy+z*cy;ctx.fillRect(canvas.width/2+a*s,canvas.height/2-(y*cp-b*sp)*s,1.5,1.5)}
}
async function preview(id){
 const res=await get('/api/jobs/'+id+'/mesh.glb');if(!res.ok)throw Error('GLB indisponible');
 const data=await res.arrayBuffer(),dv=new DataView(data);
 if(dv.getUint32(0,true)!==0x46546c67)throw Error('GLB invalide');
 const n=dv.getUint32(12,true),doc=JSON.parse(new TextDecoder().decode(new Uint8Array(data,20,n))),bin=20+n+8,points=[];
 for(const mesh of doc.meshes||[])for(const p of mesh.primitives||[]){
  const a=doc.accessors[p.attributes.POSITION],b=doc.bufferViews[a.bufferView];
  if(a.componentType!==5126||a.type!=='VEC3'||a.sparse||b.buffer!==0)continue;
  const stride=b.byteStride||12,base=bin+(b.byteOffset||0)+(a.byteOffset||0),step=Math.max(1,Math.ceil(a.count/50000));
  for(let i=0;i<a.count;i+=step){const q=base+i*stride;if(q+12>data.byteLength)throw Error('GLB tronqué');points.push(dv.getFloat32(q,true),dv.getFloat32(q+4,true),dv.getFloat32(q+8,true))}
 }
 if(!points.length||!points.every(Number.isFinite))throw Error('Positions non prises en charge');
 const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];
 for(let i=0;i<points.length;i++){const k=i%3;min[k]=Math.min(min[k],points[i]);max[k]=Math.max(max[k],points[i])}
 const size=Math.max(...max.map((v,k)=>v-min[k]))||1;
 vertices=points.map((v,i)=>(v-(min[i%3]+max[i%3])/2)/size*2);render();
 $('previewStatus').textContent='Aperçu géométrique · '+vertices.length/3+' points échantillonnés · GLB texturé disponible à l’export.';
 if(meshUrl)URL.revokeObjectURL(meshUrl);meshUrl=URL.createObjectURL(new Blob([data],{type:'model/gltf-binary'}));$('download').href=meshUrl;$('download').hidden=false;
}
let drag=null;
canvas.addEventListener('pointerdown',e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)});
canvas.addEventListener('pointermove',e=>{if(!drag)return;angle+=(e.clientX-drag[0])*.01;pitch+=(e.clientY-drag[1])*.01;drag=[e.clientX,e.clientY];render()});
for(const event of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(event,()=>drag=null);
canvas.addEventListener('wheel',e=>{e.preventDefault();zoom=Math.max(.2,Math.min(5,zoom*Math.exp(-e.deltaY*.001)));render()},{passive:false});
$('file').addEventListener('change',()=>{if(sourceUrl)URL.revokeObjectURL(sourceUrl);const f=$('file').files[0];$('source').hidden=!f;if(f){sourceUrl=URL.createObjectURL(f);$('source').src=sourceUrl}$('generate').disabled=!f||!token});
const get=path=>fetch(path,{headers:{'X-W3D-Token':token}});
async function post(path,options={}){const r=await fetch(path,{method:'POST',...options,headers:{'X-W3D-Token':token,...options.headers}}),d=await r.json();if(!r.ok)throw Error(d.error);return d}
$('generate').onclick=async()=>{const f=$('file').files[0];if(!f)return;$('generate').disabled=true;try{const result=await post('/api/generate',{body:f,headers:{'X-Image-Extension':'.'+f.name.split('.').pop(),'X-Device':$('device').value,'X-Resolution':$('resolution').value,'X-Texture':$('texture').value}});$('status').textContent='Tâche créée : '+result.id.slice(0,8);await refresh()}catch(e){$('status').textContent=e.message}finally{$('generate').disabled=!$('file').files[0]}};
async function refresh(){const r=await get('/api/jobs'),data=await r.json(),box=$('jobs');if(!r.ok)throw Error(data.error);box.replaceChildren();for(const job of data.jobs.slice().reverse()){const row=document.createElement('div');row.className='job';const text=document.createElement('span');text.textContent=job.id.slice(0,8)+' · '+job.state+(job.error?' · '+job.error:'');row.append(text);if(job.state==='completed'||['queued','running'].includes(job.state)){const b=document.createElement('button');b.textContent=job.state==='completed'?'Afficher':'Annuler';b.onclick=async()=>{try{if(job.state==='completed'){await preview(job.id);current=job.id}else await post('/api/cancel/'+job.id);await refresh()}catch(e){$('status').textContent=e.message}};row.append(b)}box.append(row)}const latest=data.jobs.filter(j=>j.state==='completed').at(-1);if(latest&&!current){current=latest.id;try{await preview(current)}catch(e){$('previewStatus').textContent=e.message}}}
// The session key arrives in the address fragment printed by the server; it is kept for this tab only
// and removed from the address bar.
const key=new URLSearchParams(location.hash.slice(1)).get('token');
if(key){sessionStorage.setItem('w3d.token',key);history.replaceState(null,'',location.pathname)}
token=sessionStorage.getItem('w3d.token')||'';
try{if(!token)throw Error('Session locale absente : ouvre l’adresse complète affichée dans le terminal.');$('generate').disabled=!$('file').files[0];await refresh();setInterval(()=>refresh().catch(e=>{$('status').textContent=e.message}),2000)}catch(e){$('status').textContent=e.message}render();
