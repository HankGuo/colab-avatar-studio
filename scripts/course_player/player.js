'use strict';

const data = JSON.parse(document.querySelector('#lesson').textContent);
const $ = (q) => document.querySelector(q);
const player = $('video'), language = $('#language'), search = $('#search');
const cues = player.addTextTrack('captions','CC');
let active, activeChapter = -1, waiting = false;
$('h1').textContent = document.title = data.title;
for (const [i,t] of data.tracks.entries()) language.add(new Option(t.language,String(i)));
const clock = (ms) => [Math.floor(ms/60000),Math.floor(ms/1000)%60].map((n)=>String(n).padStart(2,'0')).join(':');
const zh = () => active.language.startsWith('zh');

function at(ms) {
  const index = active.chapters.findIndex(c => ms < c.end);
  return index === -1 ? active.chapters.length-1 : index;
}
function highlight() {
  const i = at(Math.round(player.currentTime*1000));
  if (i === activeChapter) return;
  activeChapter = i;
  $('#chapter').textContent = active.chapters[i].text;
  for (const b of document.querySelectorAll('nav button')) b.setAttribute('aria-current',String(Number(b.dataset.index)===i));
}
function list() {
  const term = search.value.toLocaleLowerCase().trim();
  const toc = $('#toc');
  toc.replaceChildren();
  active.chapters.forEach((c,i) => {
    const phrases = active.subtitles.filter(q => q.start>=c.start && q.start<c.end);
    const match = phrases.find(q => q.text.toLocaleLowerCase().includes(term));
    if (!match && !c.text.toLocaleLowerCase().includes(term)) return;
    const start = term && match ? match.start : c.start;
    const button = document.createElement('button');
    button.dataset.index = String(i);
    const tag = document.createElement('span');
    tag.className = 'number';
    tag.textContent = String(i+1).padStart(2,'0')+'  /  '+clock(start);
    const name = document.createElement('strong');
    name.textContent = c.text;
    const quote = document.createElement('small');
    quote.textContent = (match || phrases[0]).text;
    button.append(tag,name,quote);
    button.onclick = () => {
      if (waiting) return;
      player.currentTime = start/1000;
      player.play().catch(() => { $('#status').textContent=zh()?'请按播放继续':'Press play to continue.'; });
    };
    toc.append(button);
  });
  $('#empty').hidden = !!toc.childElementCount;
  activeChapter = -1;
  highlight();
}
function load(index) {
  const position = Math.round(player.currentTime*1000);
  const chapter = active ? at(position) : 0;
  const before = active?.chapters[chapter];
  const fraction = before ? Math.max(0,Math.min(1,(position-before.start)/(before.end-before.start))) : 0;
  const resume = !player.paused;
  player.pause();
  active = data.tracks[index];
  const after = active.chapters[chapter];
  waiting = language.disabled = true;
  document.documentElement.lang = active.language;
  search.value = '';
  $('#search-label').textContent = zh()?'搜索章节或字幕':'Find a chapter or a caption';
  $('#language-label').firstChild.textContent = zh()?'语言 ':'Language ';
  $('#empty').textContent = zh()?'找不到匹配章节':'No matching chapter';
  $('#status').textContent = '';
  $('#download').href = active.language+'/lesson.mp4';
  $('#captions').href = active.language+'/captions.vtt';
  const enabled = cues.mode !== 'hidden' && cues.mode !== 'disabled';
  cues.mode = 'hidden';
  while (cues.cues.length) cues.removeCue(cues.cues[0]);
  for (const cue of active.subtitles) {
    const text = cue.text.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
    cues.addCue(new VTTCue(cue.start/1000,cue.end/1000,text));
  }
  cues.mode = !before || enabled ? 'showing' : 'hidden';
  player.onloadedmetadata = () => {
    waiting = language.disabled = false;
    player.currentTime = Math.min(player.duration,(after.start+fraction*(after.end-after.start))/1000);
    list();
    if (resume) player.play().catch(() => {});
  };
  player.onerror = () => {
    waiting = language.disabled = false;
    $('#status').textContent = zh()?'无法播放。请检查本地 MP4 和浏览器编码支持。':'Check the local MP4 file and your browser codec support.';
  };
  player.src = active.language+'/lesson.mp4';
  list();
}
language.onchange = () => load(Number(language.value));
search.oninput = list;
player.ontimeupdate = highlight;
load(0);
