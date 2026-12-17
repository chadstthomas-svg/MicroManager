const options=[
 ["auto","Start with the checked JSON lookup. Optional ONNX providers must execute the graph, agree with the reference and improve measured latency."],
 ["onnx","Install the appropriate ONNX Runtime distribution. Run runtime_info, then check the execution evidence returned with review_policy. A visible driver alone cannot prove acceleration."],
 ["litert","Install the litert extra and keep classifier.tflite beside Router.json. The preview uses the LiteRT CPU interpreter. It does not load a TPU delegate."],
 ["gguf","Install the gguf extra and keep classifier.gguf beside Router.json. The MCP reads a custom 4 × 206 matrix. It will not load as a chat model in llama.cpp."]
]
const select=document.querySelector("#need")
function choose(){
 const [mode,why]=options[select.selectedIndex]
 document.querySelector("#mode").textContent=mode
 document.querySelector("#why").textContent=why
}
select.addEventListener("change",choose)
choose()
const stories = {
  Office: ["Of 384 statuses across 96 synthetic orders, 192 disagreed with the rule. The check identified the affected apps on 90 orders and kept the other six unchanged.", "187.92", "7.95"],
  XLSX: ["The invoice cap was $8,820.40. The 64 orders at or below it received a Hold proposal. The 32 orders one cent above it stayed Clear.", "161.61", "6.82"],
  DOCX: ["Of 96 orders, 24 followed an earlier approval despite a newer draft and 24 followed the approved revision. The remaining 48 needed inspection because of conflicts or expiry.", "169.99", "6.26"],
  Outlook: ["Only 24 of 96 records had a current, verified approval. The check paused on 72 records with quoted, revoked or unverified evidence.", "186.99", "5.24"],
  PPTX: ["The four-deck workflow used 88,499 tokens compared with 177,946 originally. The source rule accounted for all five avoided review calls.", "Review across four decks took 20.89 seconds compared with 41.67 seconds originally. The two workflows each ran once."]
}
const profile=document.querySelector("#profile")
const measure=document.querySelector("#measure")
const motion=document.querySelector("#motion")
const graphic=document.querySelector("#graphic")
let playing=false
function displayChart(){
  const key=profile.value, slide=key==="PPTX", idx=measure.selectedIndex
  const story=stories[key], name=(slide?["tokens","time"]:["decision","batch"])[idx]
  const url="https://huggingface.co/tablinum/MicroManager-"+key
  measure.options[0].textContent=slide?"Review tokens":"Decisions"
  measure.options[1].textContent=slide?"Review time":"Batch timing"
  const caption=slide?story[idx]:idx===0?story[0]+" This synthetic test measures rule handling. No files were edited.":
    "The same 96 synthetic orders took "+story[1]+" ms as separate calls and "+story[2]+" ms in one batch. Medians of six paired runs over warm local MCP on Windows ARM64. Both paths used the JSON CPU lookup and agreed on every decision."
  graphic.alt=caption
  graphic.src=key==="Office"&&!idx&&!playing?"assets/decision-still.webp":url+"/resolve/main/"+name+(playing?"":"-still")+".webp"
  document.querySelector("#numbers").href=url+"/blob/main/Results.json"
  document.querySelector("#explanation").textContent=caption
  motion.textContent=playing?"Show still chart":"Play animation"
  motion.setAttribute("aria-pressed",String(playing))
}
profile.addEventListener("change",displayChart)
measure.addEventListener("change",displayChart)
motion.addEventListener("click",()=>{playing=!playing;displayChart()})
displayChart()
