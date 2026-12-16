// Browser version of the public MCP scorer. No server receives observation data.
const kinds = ['table','chart','picture','text']
const labels = ['idle','review_region','review_page','inspect_overlay','wait']
const digest = '2e8be38f91a816a24401377fe1a172da2cb24d7c7f62195ebfed6976e2564b07'
const url = 'https://huggingface.co/tablinum/MicroManager-PPTX/resolve/main/Router.json'

let cached
export async function loadTree(){
  if(cached) return cached
  const res = await fetch(url,{credentials:'omit',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(12000)})
  if(!res.ok) throw Error('Could not fetch the model from Hugging Face. Check your connection and retry.')
  const data = await res.arrayBuffer()
  const hash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),x=>x.toString(16).padStart(2,'0')).join('')
  if(hash!==digest) throw Error('Model checksum mismatch. Scoring stopped.')
  return cached = JSON.parse(new TextDecoder().decode(data))
}

function check(value,message){if(!value) throw Error(message)}
const unit = n=>Number.isFinite(n) && n>=0 && n<=1
const exact = (obj,names)=>obj && typeof obj==='object' && Object.keys(obj).sort().join(' ')===names
export function score(f,model){
  check(exact(f,'changed_pixels has_source kind moving ncs1 ncs2 region'),'Use the seven fields in the example observation.')
  check(kinds.includes(f.kind) && typeof f.moving==='boolean' && typeof f.has_source==='boolean','Check the object kind and the two true/false flags.')
  check(Number.isInteger(f.changed_pixels) && f.changed_pixels>=0 && f.changed_pixels<=518400,'Changed pixels must be an integer from 0 to 518400.')
  check(Array.isArray(f.region) && f.region.length===4 && f.region.every(unit),'Use four region coordinates between 0 and 1.')
  const [l,t,r,b]=f.region
  check(l<=r && t<=b,'Use left, top, right, bottom order.')
  const signals=[f.ncs1,f.ncs2]
  for (const s of signals) check(exact(s,'advice label score') && unit(s.score) && labels.includes(s.label) && [...labels,'verify_state'].includes(s.advice),'Check signal labels, advice and scores against the sample format.')
  const path=[]
  if(!f.has_source) return {vote:'Defer',next:'Get an approved source before reviewing the change.',path}
  if(f.moving) return {vote:'Abstain',next:'Wait for the slide to stop moving and take another measurement.',path}
  const x=[f.changed_pixels,l,t,r,b,r-l,b-t,(r-l)*(b-t),...kinds.map(k=>Number(f.kind===k))]
  const names=['Changed pixels','Left','Top','Right','Bottom','Width','Height','Area',...kinds]
  signals.forEach((s,i)=>{
    x.push(s.score,...labels.map(a=>Number(s.label===a)))
    names.push((i?'Detail':'Wide')+' score',...labels.map(a=>(i?'Detail':'Wide')+' '+a))
  })
  let node=model.tree
  while(node.length===4){
    const [i,cut,left,right]=node
    const pass=x[i]<=cut
    path.push(names[i]+' · '+x[i]+(pass?' ≤ ':' > ')+cut)
    node=pass?left:right
  }
  const [n,positive]=node,p=(positive+1)/(n+2)
  const vote=p>=.5?'Repair':'Keep',support=Math.max(p,1-p)
  const wait=signals.some(s=>s.label==='wait'||s.advice==='wait'||s.advice==='verify_state')
  const next=wait?'Send to review. A visual signal asks for a pause or verification.':
    !f.changed_pixels?'Send to review. No changed pixels were measured.':
    support<model.threshold?'Send to review. Support falls below the 95% cutoff.':
    vote==='Repair'?'Check the proposed repair against the approved source before editing.':'Verify the object against the approved source before keeping it.'
  return {vote,support,next,path,total:n,agree:vote==='Repair'?positive:n-positive}
}

const MiB=1024**2
const P='http://schemas.openxmlformats.org/presentationml/2006/main'
const A='http://schemas.openxmlformats.org/drawingml/2006/main'
const R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
const C='http://schemas.openxmlformats.org/drawingml/2006/chart'
const decoder=new TextDecoder('utf-8',{fatal:true})
const crcTable=Array.from({length:256},(_,n)=>{
  for(let j=0;j<8;j++) n=(n>>>1)^((n&1)?0xedb88320:0)
  return n
})
function checksum(data){
  let v=-1
  for(const b of data)v=crcTable[(v^b)&255]^(v>>>8)
  return (v^-1)>>>0
}

// Read only slide XML and the presentation's slide list. No media or linked resources.
function archive(bytes){
  const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.length)
  const u16=i=>v.getUint16(i,true),u32=i=>v.getUint32(i,true)
  const invalid='Choose a valid, unencrypted .pptx file saved by PowerPoint.'
  let e=bytes.length-22
  while(e>=Math.max(0,bytes.length-65557) && (u32(e)!==0x06054b50 || e+22+u16(e+20)!==bytes.length))e--
  check(e>=Math.max(0,bytes.length-65557) && !u32(e+4) && u16(e+8)===u16(e+10),invalid)
  let offset=u32(e+16),remaining=32*MiB
  check(u16(e+10)<=10000 && offset+u32(e+12)===e,invalid)
  const files=new Map()
  for(let i=0;i<u16(e+10);i++){
    check(offset+46<=e && u32(offset)===0x02014b50 && !(u16(offset+8)&1),invalid)
    const len=u16(offset+28), name=decoder.decode(bytes.subarray(offset+46,offset+46+len))
    check(!files.has(name),invalid)
    files.set(name,offset)
    offset+=46+len+u16(offset+30)+u16(offset+32)
  }
  check(offset===e,invalid)
  return async name=>{
    const h=files.get(name)
    check(h!==undefined,invalid)
    const size=u32(h+24),local=u32(h+42),method=u16(h+10)
    check(size<=Math.min(remaining,4*MiB),'Slide XML exceeds the browser review limit.')
    remaining-=size
    check(local+30<=e && u32(local)===0x04034b50 && [0,8].includes(method) && u16(local+8)===method,invalid)
    const start=local+30+u16(local+26)+u16(local+28), end=start+u32(h+20)
    check(end<=u32(e+16) && end-start<=5*MiB,invalid)
    let data=bytes.subarray(start,end)
    if(method===8){
      const reader=new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader()
      data=new Uint8Array(size)
      let pos=0
      for(;;){
        const {value,done}=await reader.read()
        if(done)break
        if(pos+value.length>size){await reader.cancel();throw Error(invalid)}
        data.set(value,pos);pos+=value.length
      }
      check(pos===size,invalid)
    }
    check(data.length===size && checksum(data)===u32(h+16),invalid)
    const raw=decoder.decode(data)
    check(!/<!DOCTYPE|<!ENTITY|<\?xml-stylesheet/i.test(raw),invalid)
    const doc=new DOMParser().parseFromString(raw,'application/xml')
    check(!doc.querySelector('parsererror'),invalid)
    return doc
  }
}

export async function inspect(file){
  check(file && /\.pptx$/i.test(file.name),'Choose a .pptx file.')
  check(file.size<=64*MiB,'The file limit is 64 MB per deck.')
  const read=archive(new Uint8Array(await file.arrayBuffer()))
  const main=await read('ppt/presentation.xml')
  const refs=await read('ppt/_rels/presentation.xml.rels')
  const rels=new Map()
  for(const item of refs.documentElement.children){
    if(item.getAttribute('Type')?.endsWith('/slide') && (item.getAttribute('TargetMode')||'Internal')==='Internal'){
      rels.set(item.getAttribute('Id'),item.getAttribute('Target'))
    }
  }
  const ids=main.getElementsByTagNameNS(P,'sldIdLst')[0]?.getElementsByTagNameNS(P,'sldId')
  check(ids?.length>0 && ids.length<=300,'Use a standard PowerPoint deck of 1–300 slides.')
  const slides=new Map()
  for(const item of ids){
    const id=item.getAttribute('id'),ref=rels.get(item.getAttributeNS(R,'id'))
    check(/^\d+$/.test(id) && !slides.has(id) && /^(?:\/ppt\/)?slides\/slide\d+\.xml$/.test(ref),'Unexpected slide ID or location. Save a new copy in PowerPoint.')
    const slide=await read(ref.startsWith('/')?ref.slice(1):'ppt/'+ref)
    check(slide.documentElement.localName==='sld' && slide.documentElement.namespaceURI===P,'Invalid slide XML.')
    const count=(ns,k)=>slide.getElementsByTagNameNS(ns,k).length
    const runs=Array.from(slide.getElementsByTagNameNS(A,'t'),x=>x.textContent)
    slides.set(id,{num:slides.size+1,runs,hidden:['0','false'].includes(slide.documentElement.getAttribute('show')),
      pictures:count(P,'pic'),charts:count(C,'chart'),tables:count(A,'tbl'),shapes:count(P,'sp')})
  }
  return slides
}

export function comparison(draft,approved){
  const results=[]
  for(const [id,s] of draft){
    const old=approved?.get(id),changes=[]
    if(!approved){
      if(s.hidden)changes.push('Hidden')
      if(!s.runs.some(r=>r.trim()))changes.push('No direct text')
    }else if(!old)changes.push('Added')
    else{
      if(old.num!==s.num)changes.push('Moved from '+old.num)
      if(old.hidden!==s.hidden)changes.push(s.hidden?'Now hidden':'Now visible')
      if(old.runs.length!==s.runs.length||s.runs.some((r,i)=>r!==old.runs[i]))changes.push('Text runs changed')
      for(const k of ['charts','tables','pictures','shapes'])if(old[k]!==s[k])changes.push(k[0].toUpperCase()+k.slice(1)+' '+old[k]+' → '+s[k])
    }
    if(changes.length)results.push(['Slide '+s.num,changes.join(' · ')])
  }
  if(approved)for(const [id,s] of approved)if(!draft.has(id))results.push(['Original '+s.num,'Removed'])
  return results
}
