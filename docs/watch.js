const clips = Array.from(document.querySelectorAll(".clip"))
const links = Array.from(document.querySelectorAll("[data-target]"))
function selectRecording() {
  const active = clips.find(clip => clip.id === location.hash.slice(1)) || clips[0]
  for (const clip of clips) {
    if (clip !== active) clip.querySelector("video").pause()
    clip.hidden = clip !== active
  }
  for (const link of links) {
    if (link.dataset.target === active.id) link.setAttribute("aria-current", "true")
    else link.removeAttribute("aria-current")
  }
}
selectRecording()
window.addEventListener("hashchange", selectRecording)
