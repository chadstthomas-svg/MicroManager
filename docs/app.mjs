import {loadTree,score,inspect,comparison} from './engine.mjs'

const $=id=>document.getElementById(id)
const el=(tag,text,cls)=>{
  const n=document.createElement(tag)
  if(text!==undefined)n.textContent=text
  if(cls)n.className=cls
  return n
}
function switchTab(deck){
  $('model').hidden=deck
  $('files').hidden=!deck
  $('modeltab').setAttribute('aria-pressed',String(!deck))
  $('filetab').setAttribute('aria-pressed',String(deck))
}
$('filetab').onclick=$('own').onclick=()=>switchTab(true)
$('modeltab').onclick=()=>switchTab(false)

const picture={kind:'picture',has_source:true,changed_pixels:67459,moving:false,region:[0,0,1,1],
  ncs1:{label:'wait',score:.8568,advice:'wait'},ncs2:{label:'wait',score:.8549,advice:'wait'}}
const stable={label:'review_page',score:.96,advice:'review_page'}
const text={...picture,kind:'text',changed_pixels:84000,ncs1:stable,ncs2:stable}
const cases={picture,text,chart:{...text,kind:'chart',changed_pixels:120000},missing:{...picture,has_source:false},moving:{...picture,moving:true}}
let runId=0
function custom(){
  $('case').value='custom'
  $('fields').hidden=true
  $('edit').open=true
  runId++
  $('verdict').replaceChildren(el('h3','Ready to score'),el('p','Run the edited observation to update the result.'))
}
$('json').oninput=custom
async function run(){
  const request=++runId
  const box=$('verdict')
  box.replaceChildren(el('p','Verifying the model from Hugging Face…'))
  try{
    let f
    try{f=JSON.parse($('json').value)}catch{throw Error('Invalid JSON. Check quotes, brackets and commas or reset the example.')}
    const tree=f?.has_source===false||f?.moving===true?null:await loadTree()
    if(request!==runId)return
    const result=score(f,tree)
    const scored=result.support!==undefined
    box.replaceChildren(el('h3',result.vote),el('p',result.next,'result'))
    if(scored){
      const pct=(result.support*100).toFixed(2)+'%'
      box.append(el('b',pct+' leaf support'))
      const track=el('div',undefined,'track'), bar=el('div')
      bar.style.width=pct
      track.append(bar)
      box.append(track,el('p',result.agree+' of '+result.total+' training cases at this leaf agreed. The score includes smoothing and is not a probability of success.','note'))
      const details=el('details'),list=el('ol')
      for(const step of result.path)list.append(el('li',step))
      details.append(el('summary','Show the decision path'),list)
      box.append(details,el('small','669-byte tree verified · No edit authorized'))
    }else box.append(el('small','A fixed rule handled this case. The tree did not run.'))
  }catch(e){
    if(request===runId)box.replaceChildren(el('h3','Unable to score'),el('p',e.message),el('small','Check the observation and your connection to Hugging Face.'))
  }
}
function choose(key){
  if(key==='custom'){custom();return}
  const f=cases[key]
  $('case').value=key
  $('fields').hidden=false
  $('edit').open=false
  $('json').value=JSON.stringify(f,null,2)
  $('pixels').textContent=f.changed_pixels.toLocaleString('en-US')
  $('wide').textContent=f.ncs1.advice.replaceAll('_',' ')
  $('detail').textContent=f.ncs2.advice.replaceAll('_',' ')
  $('casenote').textContent=key==='picture'?'Recorded example from the PowerPoint evaluation.':'Illustrative input for testing the decision logic.'
  run()
}
$('case').onchange=()=>choose($('case').value)
$('run').onclick=async()=>{
  await run()
  if(innerWidth<=760)$('output').scrollIntoView({block:'start'})
}
$('reset').onclick=()=>choose('picture')
$('start').onclick=()=>{switchTab(false);choose('picture')}
choose('picture')

const out=$('results')
let checkId=0
function ready(){
  checkId++
  out.replaceChildren(el('h3','Ready to check'),el('p','Try the sample pair to see a revised figure, a hidden slide and a new slide. Or choose your own files on this device.'))
  const links=el('p')
  for(const [key,title] of [['draft','Sample draft'],['approved','Sample original']]){
    const a=el('a',title)
    a.href='assets/'+key+'.pptx'
    a.download=key+'.pptx'
    if(links.childNodes.length)links.append(' · ')
    links.append(a)
  }
  out.append(links)
}
async function sample(name){
  const res=await fetch('assets/'+name+'.pptx')
  if(!res.ok)throw Error('Sample deck unavailable. Retry or choose your own files.')
  return new File([await res.blob()],name+'.pptx')
}
async function review(isSample){
  const request=++checkId
  out.replaceChildren(el('p','Reading slides locally…'))
  try{
    const file=isSample?await sample('draft'):$('draft').files[0]
    const original=isSample?await sample('approved'):$('approved').files[0]
    if(!file)throw Error('Choose a draft first or try the sample decks.')
    const draft=await inspect(file)
    const approved=original?await inspect(original):null
    if(request!==checkId)return
    const rows=comparison(draft,approved)
    out.replaceChildren(el('small',isSample?'Sample decks · Structural checks only':'Your files · Structural checks only'))
    out.append(el('h3',rows.length+' '+(rows.length===1?'slide':'slides')+' flagged'))
    const counts=Object.fromEntries(['pictures','charts','tables','shapes'].map(k=>[k,[...draft.values()].reduce((a,s)=>a+s[k],0)]))
    if(approved){
      out.append(el('p','Approved · '+approved.size+' slides   /   Draft · '+draft.size+' slides'))
    }else{
      out.append(el('p',draft.size+' slides · '+Object.entries(counts).map(([k,n])=>n+' '+k).join(' · ')))
    }
    if(rows.length){
      const scroll=el('div',undefined,'scroll'),table=el('table')
      for(const [label,what] of rows){
        const tr=el('tr')
        tr.append(el('th',label),el('td',what))
        table.append(tr)
      }
      scroll.append(table);out.append(scroll)
    }else out.append(el('p',approved?'No changes detected in the checked fields.':'No hidden or text-free slides detected.'))
    const save=el('button','Download report ↓','plain')
    save.onclick=()=>{
      const body={scope:'Structural checks only',tree_used:false,sample:isSample,draft_slides:draft.size,draft_objects:counts,approved_slides:approved?.size,findings:rows}
      const link=el('a')
      link.href=URL.createObjectURL(new Blob([JSON.stringify(body,null,2)],{type:'application/json'}))
      link.download='MicroManager-report.json'
      link.click()
      setTimeout(()=>URL.revokeObjectURL(link.href),1000)
    }
    out.append(save)
  }catch(e){
    if(request!==checkId)return
    out.replaceChildren(el('h3','Check the file'),el('p',e.message),el('small','Use an unencrypted .pptx in a current browser.'))
  }
  if(innerWidth<=760)out.scrollIntoView({block:'center'})
}
$('inspect').onclick=()=>review(false)
$('sample').onclick=()=>review(true)
$('clear').onclick=()=>{$('draft').value='';$('approved').value='';ready()}
$('draft').onchange=$('approved').onchange=ready
ready()

function openSection(){
  if(location.hash==='#check'||location.hash==='#demo'){
    switchTab(location.hash==='#check')
    $('lab').scrollIntoView()
  }
}
window.addEventListener('hashchange',openSection)
openSection()

let scene='tokens',pause=matchMedia('(prefers-reduced-motion: reduce)').matches
function chart(){
  for(const name of ['tokens','time'])$(name).setAttribute('aria-pressed',String(scene===name))
  $('motion').textContent=pause?'Play motion':'Stop motion'
  $('chart').src='https://huggingface.co/tablinum/MicroManager-PPTX/resolve/main/'+scene+(pause?'-still':'')+'.webp'
  $('chart').alt=scene==='tokens'?'89,447 fewer tokens in the combined workflow, down 50.3%.':'20.78 seconds saved in the review step, down 49.9%.'
}
$('motion').onclick=()=>{pause=!pause;chart()}
for(const n of ['tokens','time'])$(n).onclick=()=>{scene=n;chart()}
chart()
