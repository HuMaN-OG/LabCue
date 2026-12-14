const $ = id => document.getElementById(id);
let project, cloud, result, busy = false;
async function historyList(){const rows=await request("/api/projects");const sel=$("history");sel.replaceChildren(new Option("Select a project", ""));for(const r of rows)sel.add(new Option(r.title+" · "+r.updated,r.job));if(project)sel.value=project.job;}
function say(text) { $("status").textContent = text; }
function stamp(seconds) {
  const ms = Math.round(seconds * 1000);
  return String(Math.floor(ms/60000)).padStart(2,"0") + ":" + String(Math.floor(ms/1000)%60).padStart(2,"0") + "." + String(Math.floor(ms/100)%10);
}
async function request(url, options) {
  const r = await fetch(url, options);
  if (!r.ok) {
    let detail; try { detail = (await r.json()).detail; } catch {}
    throw Error(typeof detail === "string" ? detail : "Request failed (" + r.status + ").");
  }
  return r.json();
}
function enabled() {
  const approved = [...document.querySelectorAll(".cue")].filter(el => el.querySelector("input").checked);
  $("render").disabled = busy || !project || approved.some(el => !el.querySelector("textarea").value.trim());
  $("saveReview").disabled=busy||!project; $("reopen").disabled=busy; $("delete").disabled=busy; $("sample").disabled = busy; $("uploadOpen").disabled = busy;
  $("manual").disabled = busy || !$("file").files.length;
  $("analyze").disabled = busy || !cloud?.configured || !$("file").files.length;
  document.querySelectorAll(".cue input,.cue textarea").forEach(el => el.disabled = busy);
}
async function task(message, work) {
  if (busy) return;
  busy = true; enabled(); say(message);
  try { await work(); } catch (err) { say(err.message); } finally { busy = false; enabled(); }
}
function mediaURL(name) { return "/api/" + project.job + "/media/" + name; }
function exportURL(name) { return "/api/" + project.job + "/exports/" + result.version + "/" + name; }
function playback(useOutput, force=false) {
  const video = $("video"), src = useOutput ? exportURL("described.mp4") : mediaURL("source.mp4");
  if (force || video.getAttribute("src") !== src) {
    video.replaceChildren(); video.src = src;
    if (useOutput) {
      const track = document.createElement("track");
      track.kind="captions"; track.label="English captions"; track.srclang="en"; track.src=exportURL("captions.vtt");
      video.append(track);
    }
  }
  for (const [id, selected] of [["original",!useOutput],["described",useOutput]]) {
    $(id).classList.toggle("selected",selected); $(id).setAttribute("aria-pressed",String(selected));
  }
  $("described").disabled = !result;
}
function clearExport() {
  if (result) {
    result = null; $("exports").hidden = true; playback(false);
    document.querySelectorAll(".outcome").forEach(el => el.textContent = "");
  }
  enabled();
}
function openProject(data) {
  project=data; result=null; $("exports").hidden=true;
  $("title").textContent=data.title;
  $("origin").textContent=data.mode==="sample" ? "Worked example · Authored cues and local demo voices" : data.mode==="manual" ? "Your upload · Manual descriptions and local voice" : data.mode==="azure" ? "Advanced Azure mode · verify provider outputs" : "Your upload · "+data.mode+" · "+JSON.stringify(data.providers||{});
  $("duration").textContent=stamp(data.duration);
  $("count").textContent=data.cues.length+(data.cues.length===1?" cue":" cues");
  playback(false,true); $("transcript").replaceChildren(); $("cues").replaceChildren();
  for (const p of data.phrases) {
    const row=document.createElement("p"), time=document.createElement("span");
    time.className="time"; time.textContent=stamp(p.start); row.append(time,document.createTextNode(p.text)); $("transcript").append(row);
  }
  if (!data.phrases.length) $("transcript").textContent=data.mode==="manual"?"Local review measures pauses in the original audio. Speech transcription is available in Azure mode.":"No speech was transcribed.";
  for (const cue of data.cues) {
    const el=$("cue-template").content.firstElementChild.cloneNode(true);
    el.dataset.id=cue.id; el.dataset.review=cue.review_status||"pending";
    el.querySelector(".seek").textContent=stamp(cue.at);
    el.querySelector(".seek").onclick=()=>{ $("video").currentTime=cue.at; $("video").play().catch(()=>{}); };
    const field=el.querySelector("textarea"); field.value=cue.text;field.placeholder="Describe what visibly changed.";field.setAttribute("aria-label","Description at "+stamp(cue.at));
    field.oninput=()=>{el.querySelector("input").checked=false;el.dataset.review="pending";el.classList.remove("rejected");clearExport();};
    const check=el.querySelector("input");check.setAttribute("aria-label","Approve cue at "+stamp(cue.at));check.checked=cue.review_status==="approved";check.onchange=()=>{el.dataset.review=check.checked?"approved":"pending";el.classList.remove("rejected");clearExport();};el.querySelector(".reject").onclick=()=>{check.checked=false;el.dataset.review="rejected";el.classList.add("rejected");clearExport();};if(el.dataset.review==="rejected")el.classList.add("rejected");el.querySelector(".evidence").textContent=[cue.classification,cue.evidence_quality,cue.new_text?.join("; "),cue.nearby_transcript?"Nearby speech: "+cue.nearby_transcript:""].filter(Boolean).join(" · ");
    for (const label of ["before","after"]) {
      const fig=document.createElement("figure"),link=document.createElement("a"),img=document.createElement("img"),cap=document.createElement("figcaption");
      const name=label==="before"?"Before":"After"; img.src=mediaURL(cue[label]);img.alt=name+" screen for cue at "+stamp(cue.at);
      link.href=img.src;link.target="_blank";link.rel="noopener";link.append(img);cap.textContent=name;fig.append(link,cap);el.querySelector(".frames").append(fig);
    }
    $("cues").append(el);
  }
  if (!data.cues.length) $("cues").textContent="No distinct, unspoken action was identified in the sampled frames. Try a clip with a clearer screen change.";
  showMetrics(data.coverage); if(data.latest_export){result=data.latest_export;showExport();} enabled(); say("");historyList().catch(e=>say(e.message));
}
$("original").onclick=()=>playback(false); $("described").onclick=()=>playback(true);
$("sample").onclick=()=>task("Opening example…",async()=>openProject(await request("/api/sample",{method:"POST"})));
$("uploadOpen").onclick=()=>$("upload").showModal();
$("file").onchange=enabled;
function upload(live) {
  const file=$("file").files[0];
  if (!file) return;
  $("upload").close();
  task(live?"Analyzing speech and screen changes with Azure…":"Finding screen changes and audio pauses locally…",async()=>{
    if(file.size>200*1024*1024) throw Error("Choose a video smaller than 200 MiB.");
    const hybrid=$("stt").value==="azure"||$("tts").value==="azure"||$("ocr").value==="azure";const path=live?"/api/analyze":hybrid?"/api/hybrid":"/api/offline";
    openProject(await request(path+"?stt="+$("stt").value+"&tts="+$("tts").value+"&ocr="+$("ocr").value+"&title="+encodeURIComponent(file.name),{method:"POST",headers:{"Content-Type":"application/octet-stream"},body:file}));
  });
}
$("analyze").onclick=()=>upload(true);
$("manual").onclick=()=>upload(false);
$("render").onclick=()=>task("Measuring the narration and fitting it into pauses…",async()=>{
  const cues=[...document.querySelectorAll(".cue")].filter(el=>el.querySelector("input").checked).map(el=>({id:Number(el.dataset.id),text:el.querySelector("textarea").value.trim()}));
  await request("/api/projects/"+project.job+"/review",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({cues:reviewRows()})});
  result=await request("/api/"+project.job+"/render",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({cues})});
  showExport(); showMetrics((await request("/api/projects/"+project.job)).coverage);say("Your reviewed video is ready.");
});
function showExport(){
  for (const c of result.cues) {
    document.querySelector('.cue[data-id="'+c.id+'"] .outcome').textContent=c.start===null?"Text only · Voice would not fit. Shorten the line to try again.":"Narrated "+stamp(c.start)+" – "+stamp(c.end);
  }
  $("links").replaceChildren();
  for (const [file,label] of [["described.mp4","Described MP4"],["captions.vtt","Captions (VTT)"],["review.json","Review (JSON)"],["captions.srt","SRT"],["transcript.txt","Written transcript"],["events.csv","Events CSV"],["report.html","HTML report"]]) {
    const a=document.createElement("a");a.href=exportURL(file);a.textContent=label;a.download=file;$("links").append(a);
  }
  const count=result.cues.filter(c=>c.start!==null).length;
  $("summary").textContent=count+" narrated · "+(result.cues.length-count)+" text only. The review includes each approved cue and its timing.";
  $("exports").hidden=false;playback(true);
}
function showMetrics(m){$("metrics").textContent=m?`Detected events: ${m.meaningful} · Written coverage: ${m.written_percent??"N/A"}% · Spoken coverage: ${m.spoken_percent??"N/A"}% · Reviewed: ${m.reviewed} · Heuristic, not certification`:"Authored demonstration";}
$("reopen").onclick=()=>task("Opening saved project…",async()=>{if($("history").value)openProject(await request("/api/projects/"+$("history").value));});
$("delete").onclick=()=>{const id=$("history").value;if(id&&confirm("Delete this project and its video files?"))task("Deleting…",async()=>{await request("/api/projects/"+id,{method:"DELETE"});if(project?.job===id){project=null;result=null;$("video").removeAttribute("src");$("video").load();$("cues").replaceChildren();$("transcript").replaceChildren();$("exports").hidden=true;$("title").textContent="Tutorial workspace";$("origin").textContent="Choose a saved project or open a video.";$("metrics").textContent="";}await historyList();say("Deleted.");});};
function reviewRows(){return [...document.querySelectorAll(".cue")].map(el=>({id:Number(el.dataset.id),text:el.querySelector("textarea").value.trim(),review_status:el.querySelector("input").checked?"approved":el.dataset.review||"pending"}));}
$("saveReview").onclick=()=>task("Saving review…",async()=>{const d=await request("/api/projects/"+project.job+"/review",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({cues:reviewRows()})});openProject(d);say("Review saved.");});
async function init(){
  try {
    cloud=await request("/api/status");
    $("cloud").textContent=cloud.speech_available?"Azure Speech configured · not live verified":"Offline · Azure disabled";
    $("connection").textContent=cloud.speech_available?"Azure Speech configured; calls occur only for selected providers.":"Offline mode is ready. Configure Azure F0 only if you have verified your resource.";
    for(const id of ["stt","tts"])$(id).querySelector('option[value="azure"]').disabled=!cloud.speech_available;$("ocr").querySelector('option[value="azure"]').disabled=!cloud.vision_available;await historyList();enabled();
  }catch(e){say(e.message);}
}
init();
