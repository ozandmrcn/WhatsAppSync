#!/usr/bin/env python3
"""WhatsApp Sohbet Arşivi — Senkronizasyon ve HTML Üretici.

newdata/ klasöründeki WhatsApp yedeklerini (klasör + .zip) okur,
sohbet .txt dosyalarını ayrıştırır, medyayı kopyalar ve modern
bir web arayüzü (index.html + chat sayfaları) üretir.
"""

import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from datetime import datetime
from html import escape as _esc
from urllib.parse import quote as _quote
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except UnicodeEncodeError:
        text = ' '.join(str(a) for a in args)
        print(text.encode('ascii', 'replace').decode('ascii'), **kwargs)
NEWDATA_DIR = BASE_DIR / 'newdata'
SYNCED_DIR = BASE_DIR / 'synceddata'
HTML_DIR = SYNCED_DIR / 'html'
MEDIA_DIR = SYNCED_DIR / 'media'
JSON_DIR = SYNCED_DIR / 'json'
BACKUP_DIR = SYNCED_DIR / 'backups'

IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp'}
VIDEO_EXTS = {'.mp4', '.mov', '.avi', '.mkv', '.3gp'}
AUDIO_EXTS = {'.m4a', '.mp3', '.ogg', '.opus', '.wav', '.aac'}
DOC_EXTS = {'.pdf', '.docx', '.doc', '.xlsx', '.xls', '.pptx', '.txt', '.vcf', '.csv'}
STICKER_EXTS = {'.webp'}

PAGE_SIZE = 3000  # Sayfalama esigi

for d in [SYNCED_DIR, HTML_DIR, MEDIA_DIR, JSON_DIR, BACKUP_DIR]:
    d.mkdir(parents=True, exist_ok=True)


def esc(s):
    return _esc(str(s)) if s else ''

def urlpath(s):
    """Dosya yolu icin temizleme — sadece Unicode kontrol karakterlerini temizle."""
    if not s:
        return ''
    return str(s).strip('\u200e\u200f\ufeff')


def norm(text):
    return text.replace('\r\n', '\n').replace('\r', '\n').replace('\u200e', '').replace('\u200f', '').replace('\ufeff', '')


def read_text(path):
    for enc in ('utf-8-sig', 'utf-8', 'latin-1'):
        try:
            return Path(path).read_text(encoding=enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
    return Path(path).read_text(encoding='utf-8', errors='replace')


def backup_before_changes():
    index = SYNCED_DIR / 'index.html'
    if not index.exists():
        return
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    dest = BACKUP_DIR / f'index_{ts}.html'
    shutil.copy2(index, dest)
    existing = sorted(BACKUP_DIR.glob('index_*.html'))
    while len(existing) > 5:
        existing.pop(0).unlink()


# ── ZIP cozucu ──────────────────────────────────────────────────
def extract_zips(newdata_dir):
    temp_dirs = []
    for zf in newdata_dir.glob('*.zip'):
        tmp = tempfile.mkdtemp(prefix='wpzip_')
        try:
            with zipfile.ZipFile(zf, 'r') as z:
                z.extractall(tmp)
            temp_dirs.append(tmp)
        except Exception as e:
            safe_print(f'  UYARI: {zf.name} acilamadi: {e}')
            shutil.rmtree(tmp, ignore_errors=True)
    return temp_dirs


# ── Chat .txt parser ────────────────────────────────────────────
CHAT_LINE_RE = re.compile(
    r'^(\d{1,2}\.\d{1,2}\.\d{4}\s+\d{1,2}:\d{2})\s+-\s+(.+?):\s?(.*)$'
)
SYSTEM_LINE_RE = re.compile(
    r'^(\d{1,2}\.\d{1,2}\.\d{4}\s+\d{1,2}:\d{2})\s+-\s+(.*)$'
)
MEDIA_RE = re.compile(r'(IMG|VID|AUD|STK|DOC)-(\d{8})-WA(\d+)\.(jpg|jpeg|png|gif|mp4|m4a|opus|wav|ogg|webp|pdf)', re.I)


def parse_chat_file(filepath):
    """WhatsApp .txt dosyasını mesaj listesine dönüştürür."""
    lines = norm(read_text(filepath)).split('\n')
    messages = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        m = CHAT_LINE_RE.match(line)
        if m:
            date_str, sender, content = m.group(1), m.group(2), m.group(3)
            try:
                dt = datetime.strptime(date_str, '%d.%m.%Y %H:%M')
            except ValueError:
                dt = None
            messages.append({
                'date': dt,
                'date_str': date_str,
                'sender': sender.strip(),
                'content': content.strip(),
                'type': classify_message(content.strip()),
            })
        else:
            ms = SYSTEM_LINE_RE.match(line)
            if ms:
                date_str, content = ms.group(1), ms.group(2)
                try:
                    dt = datetime.strptime(date_str, '%d.%m.%Y %H:%M')
                except ValueError:
                    dt = None
                messages.append({
                    'date': dt,
                    'date_str': date_str,
                    'sender': '',
                    'content': content.strip(),
                    'type': 'system',
                })
            elif messages:
                messages[-1]['content'] += '\n' + line
    return messages


def classify_message(content):
    """Mesajın türünü belirle: text, image, video, audio, sticker, document, empty, system."""
    if not content:
        return 'empty'
    m = MEDIA_RE.search(content)
    if m:
        ext = m.group(4).lower()
        prefix = m.group(1).upper()
        if prefix == 'STK' or ext == 'webp':
            return 'sticker'
        if prefix == 'IMG' or ext in {'.jpg', '.jpeg', '.png', '.gif'}:
            return 'image'
        if prefix == 'VID' or ext in {'.mp4', '.mov'}:
            return 'video'
        if prefix == 'AUD' or ext in AUDIO_EXTS:
            return 'audio'
        if prefix == 'DOC' or ext in DOC_EXTS:
            return 'document'
    ext = Path(content.split('(')[0].strip().split()[-1] if content.split('(')[0].strip() else '').suffix.lower()
    if ext in IMAGE_EXTS:
        return 'image'
    if ext in VIDEO_EXTS:
        return 'video'
    if ext in AUDIO_EXTS:
        return 'audio'
    if ext in DOC_EXTS:
        return 'document'
    return 'text'


def extract_media_filename(content):
    """Mesaj içindeki medya dosya adını çıkar."""
    m = MEDIA_RE.search(content)
    if m:
        prefix = m.group(1).upper()
        date_part = m.group(2)
        num_part = m.group(3)
        ext = m.group(4).lower()
        return f'{prefix}-{date_part}-WA{num_part}.{ext}', prefix
    parts = content.split('(dosya ekli)')
    if len(parts) > 1:
        fname = parts[0].strip().strip('\u200e\u200f\ufeff')
        if fname:
            return fname, ''
    return None, ''


def clean_filename(fname):
    """Dosya adindaki Unicode kontrol karakterlerini temizle."""
    if not fname:
        return fname
    return fname.strip('\u200e\u200f\ufeff').strip()


# ── Medya kopyalama ────────────────────────────────────────────
def copy_media(chat_dir, chat_name, synced_media_dir):
    """Chat klasöründeki medya dosyalarını synceddata/media/chat_name/ altına kopyalar."""
    if not chat_dir or not Path(chat_dir).is_dir():
        return {}
    dest_dir = synced_media_dir / chat_name
    dest_dir.mkdir(parents=True, exist_ok=True)
    copied = {}
    for f in sorted(Path(chat_dir).iterdir()):
        if f.is_dir():
            continue
        clean_name = clean_filename(f.name)
        if f.suffix.lower() in IMAGE_EXTS | VIDEO_EXTS | AUDIO_EXTS | DOC_EXTS | STICKER_EXTS:
            target = dest_dir / clean_name
            if not target.exists() or target.stat().st_size != f.stat().st_size:
                shutil.copy2(f, target)
            copied[clean_name] = str(target.relative_to(SYNCED_DIR))
    return copied


# ── JSON kalıcılık ─────────────────────────────────────────────
def save_chat_json(chat_name, slug, messages, media_map):
    """Parsed mesajlari JSON'a kaydet (gelecek birlestirmeler icin)."""
    JSON_DIR.mkdir(parents=True, exist_ok=True)
    json_path = JSON_DIR / f'{slug}.json'
    data = {
        'name': chat_name,
        'slug': slug,
        'messages': [
            {**m, 'date': m['date'].isoformat() if m.get('date') else None}
            for m in messages
        ],
        'media_map': media_map,
    }
    json_path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')


def load_chat_json(slug):
    """JSON'dan mesajlari yukle. Yoksa None dondur."""
    json_path = JSON_DIR / f'{slug}.json'
    if not json_path.exists():
        return None
    data = json.loads(json_path.read_text(encoding='utf-8'))
    data['messages'] = [
        {**m, 'date': datetime.fromisoformat(m['date']) if m.get('date') else None}
        for m in data['messages']
    ]
    return data


# ── Sohbet klasörlerini bul ────────────────────────────────────
_CHAT_LINE_RE = re.compile(r'^\d{1,2}\.\d{2}\.\d{4} \d{2}:\d{2}\s*-\s*.+?:\s*.+')


def _pick_chat_txt(txt_files, chat_name=''):
    """Birden fazla txt varsa klasor/zip ismiyle eslesen txtyi sec."""
    if len(txt_files) == 1:
        return txt_files[0]
    # 1) Isim eslesmesi varsa onu sec (en guvenilir)
    if chat_name:
        clean = chat_name.replace(' ile WhatsApp Sohbeti', '').strip().lower()
        for tf in txt_files:
            if clean in tf.stem.lower():
                return tf
    # 2) Hic eslesme yoksa en buyuk dosyayi don
    return max(txt_files, key=lambda f: f.stat().st_size)
def find_chat_dirs(base_dir):
    """Verilen dizindeki tüm WhatsApp sohbet klasörlerini döndürür."""
    chats = {}
    if not base_dir or not Path(base_dir).is_dir():
        return chats
    for item in sorted(Path(base_dir).iterdir()):
        if item.is_dir():
            txt_files = list(item.glob('*.txt'))
            if txt_files:
                chats[item.name] = {
                    'dir': str(item),
                    'txt': str(_pick_chat_txt(txt_files, item.name)),
                }
        elif item.suffix.lower() == '.zip':
            tmp = tempfile.mkdtemp(prefix='wpzip_')
            try:
                with zipfile.ZipFile(item, 'r') as z:
                    z.extractall(tmp)
                tmp_path = Path(tmp)
                # ZIP icinde klasor var mi kontrol et
                subdirs = [d for d in tmp_path.iterdir() if d.is_dir()]
                if subdirs:
                    for sub in subdirs:
                        txt_files = list(sub.glob('*.txt'))
                        if txt_files:
                            chats[sub.name] = {
                                'dir': str(sub),
                                'txt': str(_pick_chat_txt(txt_files, sub.name)),
                                'zip_source': str(item),
                                'tmp_dir': tmp,
                            }
                else:
                    # ZIP icinde dosyalar dogrudan var — klasor olustur
                    chat_name = item.stem
                    chat_dir = tmp_path / chat_name
                    chat_dir.mkdir(exist_ok=True)
                    for f in tmp_path.iterdir():
                        if f.is_file():
                            f.rename(chat_dir / f.name)
                    txt_files = list(chat_dir.glob('*.txt'))
                    if txt_files:
                        chats[chat_name] = {
                            'dir': str(chat_dir),
                            'txt': str(_pick_chat_txt(txt_files, chat_name)),
                            'zip_source': str(item),
                            'tmp_dir': tmp,
                        }
            except Exception as e:
                safe_print(f'  UYARI: {item.name} acilamadi: {e}')
                shutil.rmtree(tmp, ignore_errors=True)
    return chats


# ── HTML uretimi ────────────────────────────────────────────────
MODAL_JS = r"""<script>
(function(){
var overlay=document.getElementById('media-modal');
if(!overlay)return;
var STRIP_MAX=64;
var content=overlay.querySelector('.modal-content');
var caption=overlay.querySelector('.modal-caption');
var strip=overlay.querySelector('.modal-strip');
var stripPrev=document.querySelector('.strip-nav.prev');
var stripNext=document.querySelector('.strip-nav.next');
var items=[];
var idx=0;
var thumbCache={};
var currentId='';
function refreshItems(){items=Array.from(document.querySelectorAll('.msg-media[data-modal-src],.msg-sticker[data-modal-src],.msg-audio[data-modal-src]'));}
function updStripNav(){
  if(!strip)return;
  if(stripPrev)stripPrev.disabled=strip.scrollLeft<=2;
  if(stripNext)stripNext.disabled=strip.scrollLeft+strip.clientWidth>=strip.scrollWidth-2;
}
function makeVideoThumb(src,imgEl,pbEl){
  if(thumbCache[src]){imgEl.src=thumbCache[src];imgEl.style.display='block';if(pbEl)pbEl.style.display='none';return;}
  var v=document.createElement('video');v.muted=true;v.preload='metadata';v.playsInline=true;v.style.display='none';
  document.body.appendChild(v);
  function draw(){try{var c=document.createElement('canvas');c.width=112;c.height=112;c.getContext('2d').drawImage(v,0,0,c.width,c.height);var data=c.toDataURL('image/jpeg',0.55);thumbCache[src]=data;imgEl.src=data;imgEl.style.display='block';if(pbEl)pbEl.style.display='none';}catch(e){}try{v.remove();}catch(e){}}
  v.addEventListener('loadeddata',function(){try{v.currentTime=Math.min(0.1,(v.duration||2)/2);}catch(e){}v.addEventListener('seeked',draw,{once:true});try{v.play().then(function(){v.pause();}).catch(function(){});}catch(e){}}  ,{once:true});
  v.addEventListener('error',function(){try{v.remove();}catch(e){}},{once:true});v.src=src;v.load();
}
function renderStrip(){
  if(!strip)return;strip.innerHTML='';
  var half=Math.floor(STRIP_MAX/2);var from=Math.max(0,idx-half);var to=Math.min(items.length,from+STRIP_MAX);
  for(var j=from;j<to;j++){(function(j){var t=document.createElement('div');var el=items[j];var isVid=(el.getAttribute('data-modal-type')||'image')==='video';var isAud=(el.getAttribute('data-modal-type')||'image')==='audio';
  t.className='strip-item'+(j===idx?' active':'');
  if(isAud){t.innerHTML='<span style="display:flex;align-items:center;justify-content:center;width:100%;height:100%;font-size:22px;color:#fff">&#127925;</span>';}
  else{var im=document.createElement('img');im.src=el.getAttribute('data-modal-src');im.loading='lazy';im.alt='';t.appendChild(im);
  if(isVid){im.style.display='none';var pb=document.createElement('span');pb.className='strip-play';pb.textContent='\u25B6';t.appendChild(pb);makeVideoThumb(el.getAttribute('data-modal-src'),im,pb);}}
  t.addEventListener('click',function(){show(j);});strip.appendChild(t);})(j);}
  var act=strip.querySelector('.active');if(act&&act.scrollIntoView){act.scrollIntoView({inline:'center',block:'nearest'});}updStripNav();
}
function show(i){refreshItems();if(!items.length)return;if(i<0)i=items.length-1;if(i>=items.length)i=0;idx=i;var el=items[i];currentId=el.id||'';var src=el.getAttribute('data-modal-src');var type=el.getAttribute('data-modal-type')||'image';var cap=el.getAttribute('data-modal-caption')||'';
  content.innerHTML='';if(type==='video'){var v=document.createElement('video');v.src=src;v.controls=true;v.autoplay=true;v.style.maxWidth='90vw';v.style.maxHeight='78vh';content.appendChild(v);}else if(type==='audio'){var a=document.createElement('audio');a.src=src;a.controls=true;a.autoplay=true;a.style.width='400px';a.style.maxWidth='90vw';content.appendChild(a);var lbl=document.createElement('div');lbl.style.color='#ccc';lbl.style.fontSize='13px';lbl.style.marginTop='10px';lbl.textContent=cap;content.appendChild(lbl);}else{var img=document.createElement('img');img.src=src;content.appendChild(img);}
  caption.textContent=type==='audio'?'':cap;overlay.classList.add('active');renderStrip();}
function closeModal(){overlay.classList.remove('active');content.innerHTML='';if(strip)strip.innerHTML='';}
window._showModal=function(i){refreshItems();show(i);};
window._closeModal=closeModal;
var gotoBtn=document.getElementById('modal-goto-btn');
if(gotoBtn)gotoBtn.addEventListener('click',function(e){
  e.stopPropagation();
  overlay.classList.remove('active');content.innerHTML='';if(strip)strip.innerHTML='';
  if(!currentId)return;
  var target=document.getElementById(currentId);
  if(!target)return;
  var msgs=document.getElementById('messages');
  if(msgs){
    var top=target.getBoundingClientRect().top-msgs.getBoundingClientRect().top+msgs.scrollTop-80;
    msgs.scrollTo({top:top,behavior:'smooth'});
  }
  target.classList.remove('msg-highlight');
  void target.offsetWidth;
  target.classList.add('msg-highlight');
  setTimeout(function(){target.classList.remove('msg-highlight');},2000);
});
document.addEventListener('click',function(e){var el=e.target&&e.target.closest?e.target.closest('[data-modal-src]'):null;if(!el)return;if(el.closest('.strip-item'))return;var all=document.querySelectorAll('.msg-media[data-modal-src],.msg-sticker[data-modal-src],.msg-audio[data-modal-src]');for(var i=0;i<all.length;i++){if(all[i]===el){currentId=el.id||'';show(i);return;}}});
var mc=document.querySelector('.modal-close');if(mc)mc.addEventListener('click',closeModal);
var mp=document.querySelector('.modal-nav.prev');if(mp)mp.addEventListener('click',function(){show(idx-1);});
var mn=document.querySelector('.modal-nav.next');if(mn)mn.addEventListener('click',function(){show(idx+1);});
if(stripPrev)stripPrev.addEventListener('click',function(){if(strip)strip.scrollBy({left:-320,behavior:'smooth'});});
if(stripNext)stripNext.addEventListener('click',function(){if(strip)strip.scrollBy({left:320,behavior:'smooth'});});
if(strip)strip.addEventListener('scroll',updStripNav,{passive:true});
document.addEventListener('keydown',function(e){if(!overlay.classList.contains('active'))return;if(e.key==='Escape')closeModal();if(e.key==='ArrowLeft')show(idx-1);if(e.key==='ArrowRight')show(idx+1);});
overlay.addEventListener('click',function(e){if(e.target===overlay)closeModal();});
refreshItems();
})();
</script>"""

MODAL_HTML = ('<div id="media-modal" class="modal-overlay">'
              '<button class="modal-close">&times;</button>'
              '<button class="modal-nav prev">&#8249;</button>'
              '<button class="modal-nav next">&#8250;</button>'
              '<div class="modal-content"></div>'
              '<div class="modal-caption"></div>'
              '<div class="modal-actions"><button class="modal-goto" id="modal-goto-btn">&#128205; Mesaja git</button></div>'
              '<div class="strip-wrap">'
              '<button class="strip-nav prev" title="Sola kaydir">&#8249;</button>'
              '<div class="modal-strip"></div>'
              '<button class="strip-nav next" title="Saga kaydir">&#8250;</button>'
              '</div></div>')

THEME_JS = r"""<script>
(function(){
var b=document.body;var d=document.documentElement;
function applyTheme(t){b.setAttribute('data-theme',t);d.setAttribute('data-theme',t);var btn=document.querySelector('.theme-btn');if(btn)btn.innerHTML=t==='dark'?'&#9728;':'&#9790;';}
var saved=localStorage.getItem('wp-theme');
if(saved){applyTheme(saved);}
else if(window.matchMedia&&window.matchMedia('(prefers-color-scheme:dark)').matches){applyTheme('dark');localStorage.setItem('wp-theme','dark');}
else{applyTheme('light');localStorage.setItem('wp-theme','light');}
window.toggleTheme=function(){var cur=b.getAttribute('data-theme')||'light';var next=cur==='dark'?'light':'dark';applyTheme(next);localStorage.setItem('wp-theme',next);};
})();
</script>"""

THEME_BTN = '<button class="theme-btn" onclick="toggleTheme()" title="Tema degistir"></button>'
THEME_BTN_FLOAT = '<div style="position:fixed;top:16px;right:16px;z-index:9999">' + THEME_BTN + '</div>'

INLINE_JS = r"""<script>
(function(){var m=document.getElementById('messages');if(m)m.scrollTop=m.scrollHeight;})();
</script>"""

SEARCH_JS = r"""<script>
(function(){
var searchInput=document.getElementById('search-input');
var searchScope=document.getElementById('search-scope');
var chatSearchBtn=document.getElementById('chat-search-btn');
var globalSearchBtn=document.getElementById('global-search-btn');
var resultsDiv=document.getElementById('search-results');

function doChatSearch(){
  if(!searchInput)return;
  var q=searchInput.value.trim().toLowerCase();
  if(!q){document.querySelectorAll('.msg-bubble').forEach(function(b){b.style.display='';});if(resultsDiv)resultsDiv.innerHTML='';return;}
  var found=0;
  document.querySelectorAll('.msg-bubble').forEach(function(b){
    var txt=(b.textContent||'').toLowerCase();
    if(txt.indexOf(q)!==-1){b.style.display='';found++;b.style.outline='2px solid #FFFC00';}
    else{b.style.display='none';b.style.outline='';}
  });
  if(resultsDiv)resultsDiv.innerHTML='<div class="search-info"><button class="search-close" onclick="document.getElementById(\'search-results\').innerHTML=\'\';document.querySelectorAll(\'.msg-bubble\').forEach(function(b){b.style.display=\'\';b.style.outline=\'\';});">&times;</button>'+found+' sonuc bulundu</div>';
}

function doGlobalSearch(){
  if(!searchInput||!resultsDiv)return;
  var q=searchInput.value.trim().toLowerCase();
  if(!q){resultsDiv.innerHTML='';return;}
  resultsDiv.innerHTML='<div class="search-info">Aranıyor...</div>';
  var allChats=window._chatIndex||[];
  var html='';var total=0;
  for(var i=0;i<allChats.length&&total<200;i++){
    var chat=allChats[i];var chatMatches=[];
    var msgs=chat.messages||[];
    for(var j=0;j<msgs.length;j++){
      var m=msgs[j];
      if((m.content||'').toLowerCase().indexOf(q)!==-1||m.sender.toLowerCase().indexOf(q)!==-1){
        chatMatches.push(m);
      }
    }
    if(chatMatches.length>0){
      total+=chatMatches.length;
      html+='<div class="search-chat-group"><div class="search-chat-name">'+chat.name+' ('+chatMatches.length+')</div>';
      var show=chatMatches.slice(0,10);
      for(var k=0;k<show.length;k++){
        var m=show[k];
        html+='<div class="search-result" onclick="window.location.href=\''+chat.url+'\'">';
        html+='<span class="search-date">'+m.date_str+'</span> ';
        html+='<span class="search-sender">'+m.sender+':</span> ';
        html+='<span class="search-text">'+m.content.substring(0,120)+'</span></div>';
      }
      if(chatMatches.length>10)html+='<div class="search-more">...+'+chatMatches.length+' sonuc</div>';
      html+='</div>';
    }
  }
  if(total===0)html='<div class="search-info">Sonuc bulunamadi</div>';
  else html='<div class="search-info">'+total+' sonuc, '+Object.keys(allChats).length+' sohbette</div>'+html;
  resultsDiv.innerHTML=html;
}

if(chatSearchBtn)chatSearchBtn.addEventListener('click',doChatSearch);
if(globalSearchBtn)globalSearchBtn.addEventListener('click',doGlobalSearch);
if(searchInput){
  searchInput.addEventListener('keydown',function(e){
    if(e.key==='Enter'){
      if(searchScope&&searchScope.value==='global')doGlobalSearch();
      else doChatSearch();
    }
  });
}
})();
</script>"""


def build_css():
    return """<style>
*,*::before,*::after{box-sizing:border-box}
body{margin:0;font-family:'Segoe UI','Helvetica Neue',Arial,sans-serif;background:#eae6df;color:#111;transition:background .3s,color .3s}
html{transition:background .3s}

/* Layout */
.app{display:flex;height:100vh;overflow:hidden}
.sidebar{width:340px;min-width:260px;background:#fff;border-right:1px solid #e0e0e0;display:flex;flex-direction:column;transition:background .3s}
.sidebar-header{padding:14px 16px;background:#00a884;color:#fff;display:flex;align-items:center;gap:10px}
.sidebar-header h2{margin:0;font-size:17px;font-weight:700}
.sidebar-search{padding:8px 12px;border-bottom:1px solid #eee;background:#f6f6f6}
.sidebar-search input{width:100%;padding:8px 12px;border:1px solid #ddd;border-radius:20px;font-size:13px;background:#fff;outline:none;transition:border .2s}
.sidebar-search input:focus{border-color:#00a884}
.chat-list{flex:1;overflow-y:auto}
.chat-item{display:flex;align-items:center;padding:12px 16px;cursor:pointer;border-bottom:1px solid #f0f0f0;transition:background .15s;text-decoration:none;color:#111}
.chat-item:hover{background:#f5f5f5}
.chat-item.active{background:#e8f5e9}
.chat-item .avatar{width:48px;height:48px;border-radius:50%;background:#00a884;color:#fff;display:flex;align-items:center;justify-content:center;font-size:18px;font-weight:700;margin-right:12px;flex-shrink:0}
.chat-item .chat-info{flex:1;min-width:0}
.chat-item .chat-name{font-weight:600;font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chat-item .chat-preview{font-size:13px;color:#666;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px}
.chat-item .chat-meta{font-size:11px;color:#999;flex-shrink:0;margin-left:8px}
.chat-item .unread-badge{background:#25d366;color:#fff;border-radius:50%;min-width:20px;height:20px;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;padding:0 5px}

/* Main panel */
.main{flex:1;display:flex;flex-direction:column;background:#e5ddd5;background-image:url("data:image/svg+xml,%3Csvg width='60' height='60' viewBox='0 0 60 60' xmlns='http://www.w3.org/2000/svg'%3E%3Cg fill='none' fill-rule='evenodd'%3E%3Cg fill='%23d4cfc6' fill-opacity='0.3'%3E%3Cpath d='M36 34v-4h-2v4h-4v2h4v4h2v-4h4v-2h-4zm0-30V0h-2v4h-4v2h4v4h2V6h4V4h-4zM6 34v-4H4v4H0v2h4v4h2v-4h4v-2H6zM6 4V0H4v4H0v2h4v4h2V6h4V4H6z'/%3E%3C/g%3E%3C/g%3E%3C/svg%3E")}
.main-header{padding:10px 20px;background:#00a884;color:#fff;display:flex;align-items:center;gap:12px;box-shadow:0 1px 3px rgba(0,0,0,.15)}
.main-header h3{margin:0;font-size:16px;font-weight:600}
.main-header .back-btn{background:none;border:none;color:#fff;font-size:20px;cursor:pointer;padding:4px 8px;border-radius:6px;display:none}
.main-header .back-btn:hover{background:rgba(255,255,255,.15)}
.main-header .search-bar{margin-left:auto;display:flex;gap:6px;align-items:center}
.main-header .search-bar input{padding:6px 12px;border:none;border-radius:18px;font-size:13px;width:200px;outline:none}
.main-header .search-bar select{padding:5px 8px;border:none;border-radius:10px;font-size:12px;background:rgba(255,255,255,.2);color:#fff;cursor:pointer}
.main-header .search-bar button{background:#fff;color:#00a884;border:none;border-radius:18px;padding:6px 14px;font-size:12px;font-weight:600;cursor:pointer}
.main-header .search-bar button:hover{background:#e8f5e9}

/* Mesaj akisi */
.messages{flex:1;overflow-y:auto;padding:8px 16px;display:flex;flex-direction:column;gap:2px}
.msg-date-divider{position:sticky;top:0;z-index:10;text-align:center;margin:10px 0;pointer-events:none}
.msg-date-divider span{background:#d1e7dd;padding:4px 14px;border-radius:10px;font-size:12px;color:#555;font-weight:500;box-shadow:0 1px 4px rgba(0,0,0,.12)}
.msg-bubble{max-width:70%;padding:6px 10px 2px;border-radius:8px;font-size:14px;line-height:1.45;position:relative;word-wrap:break-word;overflow-wrap:break-word;min-width:60px}
.msg-bubble.sent{align-self:flex-end;background:#d9fdd3;border-top-right-radius:2px}
.msg-bubble.received{align-self:flex-start;background:#fff;border-top-left-radius:2px}
.msg-sender{font-size:12px;font-weight:700;color:#00a884;margin-bottom:2px}
.msg-bubble.sent .msg-sender{color:#06cf9c}
.msg-text{white-space:pre-wrap;word-break:break-word;overflow-wrap:anywhere}
.msg-time{font-size:11px;color:#667781;text-align:right;margin-top:2px}
.msg-media{margin:4px 0;border-radius:8px;overflow:hidden;cursor:pointer}
.msg-media img,.msg-media video{width:100%;max-height:300px;object-fit:cover;display:block;border-radius:6px}
.msg-media img:hover,.msg-media video:hover{opacity:.92}
.msg-sticker{text-align:center;margin:4px 0}
.msg-sticker img{max-width:120px;max-height:120px}
.msg-audio{margin:4px 0;border-radius:8px;overflow:hidden}
.msg-audio audio{width:100%;height:40px;border-radius:6px}
.msg-file{display:flex;align-items:center;gap:8px;padding:8px 12px;background:rgba(0,0,0,.04);border-radius:8px;margin:4px 0;text-decoration:none;color:#111;border:1px solid rgba(0,0,0,.08)}
.msg-file:hover{background:rgba(0,0,0,.08)}
.msg-file .file-icon{font-size:28px}
.msg-file .file-info{flex:1;min-width:0}
.msg-file .file-name{font-size:13px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.msg-file .file-size{font-size:11px;color:#667}
.msg-empty{padding:6px 12px;border-radius:8px;background:rgba(150,150,150,.15);font-size:13px;color:#999;font-style:italic;text-align:center;align-self:center}
.msg-system{text-align:center;font-size:12px;color:#667;padding:4px 0;font-style:italic}

/* Search results */
#search-results{max-height:300px;overflow-y:auto;padding:8px 16px;background:#fff;border-bottom:1px solid #ddd}
.search-info{font-size:13px;color:#666;padding:4px 0;font-weight:600}
.search-close{float:right;background:none;border:none;font-size:18px;cursor:pointer;color:#666;padding:0 4px;line-height:1}
.search-close:hover{color:#333}
[data-theme="dark"] .search-close{color:#aaa}
[data-theme="dark"] .search-close:hover{color:#fff}
.search-chat-group{margin-bottom:12px}
.search-chat-name{font-size:13px;font-weight:700;color:#00a884;margin-bottom:4px}
.search-result{padding:6px 10px;border-radius:8px;cursor:pointer;font-size:13px;transition:background .15s}
.search-result:hover{background:#e8f5e9}
.search-date{color:#667;font-size:11px}
.search-sender{font-weight:600;color:#00a884}
.search-text{color:#555}
.search-more{font-size:12px;color:#00a884;font-weight:600;padding:4px 10px}

/* Empty state */
.empty-state{display:flex;align-items:center;justify-content:center;height:100%;flex-direction:column;color:#667}
.empty-state h3{font-size:22px;color:#41525d;margin:0 0 8px}
.empty-state p{font-size:14px;margin:0}

/* Modal */
.modal-overlay{display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,.88);z-index:9999;justify-content:center;align-items:center;flex-direction:column}
.modal-overlay.active{display:flex}
.modal-content{max-width:90vw;max-height:80vh;position:relative}
.modal-content img,.modal-content video{max-width:90vw;max-height:78vh;border-radius:6px;object-fit:contain;display:block}
.modal-caption{text-align:center;color:#ccc;font-size:13px;margin-top:10px;min-height:18px}
.modal-close{position:fixed;top:16px;right:24px;color:#fff;font-size:32px;cursor:pointer;z-index:10000;background:none;border:none;line-height:1}
.modal-close:hover{color:#FFFC00}
.modal-nav{position:fixed;top:50%;transform:translateY(-50%);color:#fff;font-size:40px;cursor:pointer;z-index:10000;background:none;border:none;padding:16px;user-select:none;opacity:.7;transition:opacity .15s}
.modal-nav:hover{opacity:1}
.modal-nav.prev{left:8px}
.modal-nav.next{right:8px}
.strip-wrap{display:flex;align-items:center;gap:8px;max-width:92vw;margin-top:10px}
.modal-strip{display:flex;gap:8px;flex:1;min-width:0;padding:8px 12px;overflow-x:auto;background:rgba(255,255,255,.07);border-radius:10px;scrollbar-width:thin;align-items:center}
.modal-strip::-webkit-scrollbar{height:8px}
.modal-strip::-webkit-scrollbar-thumb{background:rgba(255,255,255,.35);border-radius:4px}
.strip-nav{flex:none;width:38px;height:38px;border-radius:50%;border:none;cursor:pointer;background:rgba(255,255,255,.14);color:#fff;font-size:22px;display:flex;align-items:center;justify-content:center;padding:0;transition:background .15s}
.strip-nav:hover{background:rgba(255,255,255,.3)}
.strip-item{width:56px;height:56px;flex:none;border-radius:8px;overflow:hidden;cursor:pointer;border:2px solid transparent;opacity:.75;transition:opacity .15s;background:#111}
.strip-item:hover{opacity:1}
.strip-item.active{border-color:#25d366;opacity:1}
.strip-item img{width:100%;height:100%;object-fit:cover;display:block}

/* Modal aksiyon butonlari */
.modal-actions{text-align:center;margin-top:8px}
.modal-goto{background:rgba(255,255,255,.12);color:#fff;border:1px solid rgba(255,255,255,.2);border-radius:20px;padding:6px 18px;font-size:13px;cursor:pointer;transition:all .2s}
.modal-goto:hover{background:#25d366;border-color:#25d366;color:#fff}

/* Mesaj parlatma animasyonu */
@keyframes msg-highlight{0%{box-shadow:0 0 0 0 rgba(0,168,132,.7)}50%{box-shadow:0 0 12px 4px rgba(0,168,132,.5)}100%{box-shadow:0 0 0 0 rgba(0,168,132,0)}}
.msg-highlight{animation:msg-highlight 1.5s ease-out}

/* Theme button — header icinde */
.theme-btn{width:32px;height:32px;border-radius:50%;border:2px solid rgba(255,255,255,.3);background:rgba(255,255,255,.15);color:#fff;font-size:16px;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;transition:all .25s ease;flex-shrink:0}
.theme-btn:hover{background:rgba(255,255,255,.3);transform:scale(1.1)}
[data-theme="dark"] .theme-btn{background:rgba(255,255,255,.1);border-color:rgba(255,255,255,.2)}

/* Medya FAB butonu */
.media-fab{position:fixed;right:22px;bottom:22px;z-index:5000;border:none;cursor:pointer;background:#00a884;color:#fff;font-weight:700;font-size:14px;padding:13px 20px;border-radius:50px;box-shadow:0 6px 20px rgba(0,0,0,.35);display:flex;align-items:center;gap:8px;transition:transform .15s,box-shadow .15s}
.media-fab:hover{transform:translateY(-2px);box-shadow:0 10px 26px rgba(0,0,0,.45)}
.media-fab .fab-dot{width:10px;height:10px;border-radius:50%;background:#fff;display:inline-block}

/* Medya galeri overlay */
.media-gallery{display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,.92);z-index:9998;flex-direction:column;padding:60px 20px 20px;overflow-y:auto}
.media-gallery.active{display:flex}
.media-gallery-header{display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;position:sticky;top:0;background:rgba(0,0,0,.9);padding:10px 0;border-bottom:1px solid rgba(255,255,255,.1)}
.media-gallery-header h3{margin:0;color:#fff;font-size:18px}
.media-gallery-close{background:none;border:none;color:#fff;font-size:28px;cursor:pointer;padding:4px 12px}
.media-gallery-close:hover{color:#FFFC00}
.media-gallery-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px}
.media-gallery-item{border-radius:10px;overflow:hidden;cursor:pointer;position:relative;aspect-ratio:1;background:#111;transition:transform .15s}
.media-gallery-item:hover{transform:scale(1.03)}
.media-gallery-item img,.media-gallery-item video{width:100%;height:100%;object-fit:cover;display:block}
.media-gallery-item .mg-label{position:absolute;bottom:0;left:0;right:0;padding:4px 8px;background:linear-gradient(transparent,rgba(0,0,0,.7));color:#fff;font-size:11px;text-align:center}
.media-gallery-item .mg-play{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:#fff;font-size:32px;text-shadow:0 0 8px rgba(0,0,0,.8)}

/* Responsive */
@media(max-width:768px){.sidebar{display:none}.messages{padding:8px 8px}.msg-bubble{max-width:85%}}

/* Dark theme */
[data-theme="dark"] body{background:#0b141a;color:#e9edef}
[data-theme="dark"] .sidebar{background:#111b21;border-right-color:#222d34}
[data-theme="dark"] .sidebar-header{background:#005c4b}
[data-theme="dark"] .sidebar-search{background:#111b21;border-bottom-color:#222d34}
[data-theme="dark"] .sidebar-search input{background:#202c33;color:#e9edef;border-color:#313d45}
[data-theme="dark"] .chat-item{border-bottom-color:#222d34;color:#e9edef}
[data-theme="dark"] .chat-item:hover{background:#202c33}
[data-theme="dark"] .chat-item.active{background:#2a3942}
[data-theme="dark"] .chat-item .avatar{background:#005c4b}
[data-theme="dark"] .chat-item .chat-preview{color:#8696a0}
[data-theme="dark"] .main{background:#0b141a}
[data-theme="dark"] .main-header{background:#1f2c34}
[data-theme="dark"] .main-header .search-bar input{background:#202c33;color:#e9edef}
[data-theme="dark"] .main-header .search-bar select{background:#313d45;color:#e9edef}
[data-theme="dark"] .msg-bubble.sent{background:#005c4b;color:#e9edef}
[data-theme="dark"] .msg-bubble.received{background:#1f2c34;color:#e9edef}
[data-theme="dark"] .msg-date-divider span{background:#182229;color:#8696a0;box-shadow:0 1px 4px rgba(0,0,0,.3)}
[data-theme="dark"] .msg-file{background:rgba(255,255,255,.06);border-color:rgba(255,255,255,.1);color:#e9edef}
[data-theme="dark"] .msg-file:hover{background:rgba(255,255,255,.1)}
[data-theme="dark"] .msg-empty{background:rgba(255,255,255,.08);color:#8696a0}
[data-theme="dark"] .msg-audio audio{filter:invert(.85)}
[data-theme="dark"] .msg-system{color:#8696a0}
[data-theme="dark"] .media-fab{background:#005c4b;box-shadow:0 4px 16px rgba(0,0,0,.5)}
[data-theme="dark"] .empty-state{color:#8696a0}
[data-theme="dark"] .empty-state h3{color:#e9edef}
[data-theme="dark"] .theme-btn{background:#1f2c34;color:#FFFC00;border-color:rgba(255,255,255,.15)}
[data-theme="dark"] #search-results{background:#111b21;border-bottom-color:#222d34}
[data-theme="dark"] .search-result:hover{background:#202c33}
[data-theme="dark"] .search-sender{color:#25d366}
[data-theme="dark"] .search-text{color:#d1d7db}
[data-theme="dark"] .search-date{color:#8696a0}
[data-theme="dark"] .modal-goto{background:rgba(255,255,255,.08);border-color:rgba(255,255,255,.15)}
@keyframes msg-highlight{0%{box-shadow:0 0 0 0 rgba(37,211,102,.7)}50%{box-shadow:0 0 12px 4px rgba(37,211,102,.5)}100%{box-shadow:0 0 0 0 rgba(37,211,102,0)}}
[data-theme="dark"] ::-webkit-scrollbar{width:6px}
[data-theme="dark"] ::-webkit-scrollbar-track{background:#111b21}
[data-theme="dark"] ::-webkit-scrollbar-thumb{background:#374045;border-radius:3px}

/* Index page */
.wp-hero{padding:48px 32px 36px;background:linear-gradient(135deg,#00a884,#075e54);color:#fff;text-align:center}
.wp-hero h1{margin:0 0 8px;font-size:28px}
.wp-hero p{margin:0;opacity:.85;font-size:15px}
.wp-grid{max-width:900px;margin:28px auto;padding:0 32px;display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:16px}
.wp-tile{text-decoration:none;color:#111;background:#fff;border-radius:14px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,.08);transition:transform .15s,box-shadow .15s}
.wp-tile:hover{transform:translateY(-3px);box-shadow:0 8px 20px rgba(0,0,0,.15)}
.wp-tile-head{height:6px;background:linear-gradient(90deg,#00a884,#25d366)}
.wp-tile h3{margin:12px 14px 4px;font-size:16px}
.wp-tile p{margin:0 14px 14px;font-size:13px;color:#666}
[data-theme="dark"] .wp-tile{background:#1f2c34;color:#e9edef}
[data-theme="dark"] .wp-tile p{color:#8696a0}
[data-theme="dark"] .wp-hero{background:linear-gradient(135deg,#005c4b,#00a884)}
</style>"""


def build_index(chat_names):
    """Ana sayfayı üret."""
    cards = ''
    for name in sorted(chat_names):
        slug = name_to_slug(name)
        cards += (f'<a class="wp-tile" href="html/{slug}.html">'
                  f'<div class="wp-tile-head"></div>'
                  f'<h3>{esc(name)}</h3>'
                  f'<p>Sohbeti goster</p></a>\n')
    return f'''<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>WhatsApp Sohbet Arsivi</title>
{build_css()}
</head><body>
<div class="wp-hero"><h1>WhatsApp Sohbet Arsivi</h1>
<p>Tum sohbetler modern arayuzde: mesajlar, medya, arama.</p></div>
<div class="wp-grid">{cards if cards else '<p style="text-align:center;color:#667">Henuz sohbet bulunamadi</p>'}</div>
<div class="footer" style="text-align:center;padding:32px;color:#999;font-size:12px">WhatsApp Sohbet Arsivi</div>
{THEME_BTN_FLOAT}{THEME_JS}
</body></html>'''


def _is_emoji(c):
    cp = ord(c)
    if cp in (0x200D, 0x20E3, 0xFE0F):
        return True
    if 0x2600 <= cp <= 0x27BF:
        return True
    if 0x1F300 <= cp <= 0x1FFFF:
        return True
    return False


def name_to_slug(name):
    import unicodedata, hashlib
    slug = unicodedata.normalize('NFKD', name)
    slug = re.sub(r'[^\w\s-]', '_', slug, flags=re.UNICODE)
    slug = re.sub(r'[\s]+', '_', slug).strip('_')
    # Emoji iceren isimler: orijinalde emoji var mi kontrol et
    has_emoji = any(_is_emoji(c) for c in name)
    if has_emoji:
        # Emoji'leri koruyarak temizle
        clean = ''.join(c if c.isalnum() or c in '_ -' or _is_emoji(c) else '_' for c in name)
        clean = re.sub(r'\s+', '_', clean).strip('_')
        clean = re.sub(r'_+', '_', clean).strip('_')
        if clean and len(re.sub(r'[_-]', '', clean)) >= 2:
            slug = clean
    if not slug or all(c in '_-' for c in slug):
        slug = 'chat_' + hashlib.md5(name.encode('utf-8')).hexdigest()[:8]
    elif slug[0].isdigit():
        slug = 'c_' + slug
    if any(ord(c) > 127 for c in name) or not name[0].isalnum():
        h = hashlib.md5(name.encode('utf-8')).hexdigest()[:4]
        slug = slug + '_' + h
    return slug[:80]


# ── Sayfalama ───────────────────────────────────────────────────
def split_messages_into_pages(messages, page_size=PAGE_SIZE):
    """Mesajlari gun sinirlarina gore sayfalara bol. Son sayfa en guncel mesajlari icerir."""
    if len(messages) <= page_size:
        return [messages]
    pages = []
    current_page = []
    current_date = None
    for msg in messages:
        msg_date = msg.get('date_str', '')[:10]
        if current_date and msg_date != current_date and len(current_page) >= page_size * 0.7:
            pages.append(current_page)
            current_page = []
        current_page.append(msg)
        current_date = msg_date
    if current_page:
        pages.append(current_page)
    if len(pages) > 1 and len(pages[-1]) < page_size * 0.3:
        pages[-2].extend(pages[-1])
        pages.pop()
    # Ters cevir: son sayfa (en guncel) birinci olsun
    pages.reverse()
    return pages


PAGER_CSS = """<style>
.pager-bar{display:flex;align-items:center;justify-content:center;gap:8px;padding:10px 16px;background:rgba(0,0,0,.06);border-bottom:1px solid rgba(0,0,0,.08);font-size:13px;color:#555;flex-wrap:wrap}
.pager-bar span{margin-right:8px}
.pager-btns{display:flex;gap:4px;flex-wrap:wrap}
.pager-btn{border:1px solid rgba(0,0,0,.15);background:#fff;color:#333;border-radius:6px;padding:4px 10px;font-size:12px;cursor:pointer;transition:all .15s}
.pager-btn:hover{background:#e0e0e0}
.pager-btn.active{background:#00a884;color:#fff;border-color:#00a884;font-weight:700}
[data-theme="dark"] .pager-bar{background:rgba(255,255,255,.04);border-bottom-color:rgba(255,255,255,.08);color:#8696a0}
[data-theme="dark"] .pager-btn{background:#1f2c34;color:#e9edef;border-color:rgba(255,255,255,.1)}
[data-theme="dark"] .pager-btn.active{background:#005c4b;color:#fff;border-color:#005c4b}
</style>"""


def pager_bar_html(bar_id, current_page, total_pages, total_messages):
    """Sayfa navigasyon cubugu HTML'i."""
    btns = []
    for p in range(1, total_pages + 1):
        cls = ' active' if p == current_page else ''
        btns.append(f'<button class="pager-btn{cls}" data-page="{p}">{p}</button>')
    return (f'<div class="pager-bar" id="{bar_id}">'
            f'<span>Sayfa {current_page} / {total_pages} ({total_messages} mesaj)</span>'
            f'<div class="pager-btns">{"".join(btns)}</div>'
            f'</div>')


PAGER_JS = r"""<script>
(function(){
var chatPages=window._chatPages||[];
if(!chatPages.length||chatPages.length<=1)return;
var currentPage=1;
function renderPage(page){
  if(page<1||page>chatPages.length)return;
  currentPage=page;
  var msgDiv=document.getElementById('messages');
  if(msgDiv){msgDiv.innerHTML=chatPages[page-1];msgDiv.scrollTop=0;}
  document.querySelectorAll('.pager-btn').forEach(function(b){
    var p=parseInt(b.getAttribute('data-page'),10);
    b.classList.toggle('active',p===page);
  });
  var count=(chatPages[page-1].match(/msg-bubble/g)||[]).length;
  document.querySelectorAll('.pager-bar').forEach(function(bar){
    var span=bar.querySelector('span');
    if(span)span.textContent='Sayfa '+page+' / '+chatPages.length+' ('+count+' mesaj)';
  });
}
window._renderPage=renderPage;
window._scrollToMsg=function(id,page,retries){
  if(typeof page==='number'&&page!==currentPage){renderPage(page);}
  retries=retries||0;
  setTimeout(function(){
    var el=document.getElementById(id);
    if(!el){
      if(retries<5){window._scrollToMsg(id,null,retries+1);return;}
      return;
    }
    var msgs=document.getElementById('messages');
    if(msgs){
      var top=el.getBoundingClientRect().top-msgs.getBoundingClientRect().top+msgs.scrollTop-80;
      msgs.scrollTo({top:top,behavior:'smooth'});
    }
    el.classList.remove('msg-highlight');
    void el.offsetWidth;
    el.classList.add('msg-highlight');
    setTimeout(function(){el.classList.remove('msg-highlight');},2000);
  },retries<2?150:50);
};
document.addEventListener('click',function(e){
  var btn=e.target.closest('.pager-btn');
  if(!btn)return;
  var page=parseInt(btn.getAttribute('data-page'),10);
  renderPage(page);
});
var params=new URLSearchParams(location.search);
var startPage=parseInt(params.get('page'),10);
var startMsg=params.get('msg');
if(startPage>=1&&startPage<=chatPages.length){
  renderPage(startPage);
  if(startMsg){window._scrollToMsg(startMsg);}
}
})();
</script>"""


def build_chat_page(chat_name, messages, media_map, chat_slug, all_chat_names=None, search_data=None, pages=None, pre_rendered_pages=None):
    """Tek bir sohbet icin HTML sayfasi uret. pages varsa sayfalama yap. pre_rendered_pages varsa direkt kullan."""
    # pre_rendered_pages: korunan sohbetler icin mevcut HTML'den okunan sayfalar
    if pre_rendered_pages is not None:
        page_htmls = pre_rendered_pages
        total_pages = len(page_htmls)
        all_messages = []
        search_json = json.dumps(search_data or [], ensure_ascii=False)
        modal_strip_items = []
        n_media = 0
    else:
        if pages is None:
            pages = [messages]
        total_pages = len(pages)
        # Her sayfa icin HTML uret
        page_htmls = []
        for pi, page_msgs in enumerate(pages):
            p_html = ''
            last_date = ''
            for mi, msg in enumerate(page_msgs):
                if msg['sender']:
                    pass
                date_key = msg['date'].strftime('%d.%m.%Y') if msg['date'] else ''
                if date_key and date_key != last_date:
                    p_html += f'<div class="msg-date-divider"><span>{esc(date_key)}</span></div>\n'
                    last_date = date_key
                p_html += render_message(msg, media_map, chat_name, msg_id=f'msg-{pi+1}-{mi}')
            page_htmls.append(p_html)
        # Modal strip (tum mesajlardan)
        modal_strip_items = []
        all_messages = [m for page in pages for m in page]
        for msg in all_messages:
            if msg['type'] in ('image', 'video') and msg['content']:
                fname, _ = extract_media_filename(msg['content'])
                if fname:
                    fpath = f'../media/{urlpath(chat_name)}/{urlpath(fname)}'
                    mtype = msg['type']
                    cap = f"{msg['sender']} — {msg['date_str']}"
                    modal_strip_items.append(f'<div class="strip-item" data-modal-src="{fpath}" data-modal-type="{mtype}"><img src="{fpath}" loading="lazy"></div>')
        search_json = json.dumps(search_data or [], ensure_ascii=False)
        n_media = sum(1 for m in all_messages if m['type'] in ('image', 'video', 'sticker', 'audio'))
    search_bar = (
        '<div class="search-bar">'
        '<input id="search-input" type="text" placeholder="Tum sohbetlerde ara...">'
        '<button id="global-search-btn">Ara</button>'
        '</div>')
    fab = ''
    if n_media:
        fab = (f'<button class="media-fab" onclick="openMediaGallery()">'
               f'<span class="fab-dot"></span>Medya ({n_media})</button>')
    # Sayfalama CSS ve JS
    pager_css = PAGER_CSS if total_pages > 1 else ''
    pager_js = PAGER_JS if total_pages > 1 else ''
    # Sayfa navigasyonu
    first_page_html = page_htmls[0] if page_htmls else ''
    rest_pages = page_htmls[1:] if total_pages > 1 else []
    rest_json = json.dumps(rest_pages, ensure_ascii=False) if rest_pages else '[]'
    pager_top = pager_bar_html('pager-top', 1, total_pages, len(all_messages)) if total_pages > 1 else ''
    pager_bottom = pager_bar_html('pager-bottom', 1, total_pages, len(all_messages)) if total_pages > 1 else ''
    return f'''<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(chat_name)} — WhatsApp</title>
{build_css()}
{pager_css}
</head><body>
<div class="app">
  <div class="main" style="width:100%">
    <div class="main-header">
      <a href="../index.html" class="back-btn" style="display:inline-block;font-size:20px;text-decoration:none;padding:4px 12px">&larr;</a>
      <h3 style="margin:0;flex:1">{esc(chat_name)}</h3>
      {search_bar}
      {THEME_BTN}
    </div>
    <div id="search-results"></div>
    <div class="messages" id="messages">{first_page_html if first_page_html else '<div class="empty-state"><h3>Sohbette mesaj bulunamadi</h3></div>'}</div>
    {pager_bottom}
  </div>
</div>
{fab}
<div class="media-gallery" id="media-gallery">
  <div class="media-gallery-header"><h3>{esc(chat_name)} — Medyalar</h3>
  <button class="media-gallery-close" onclick="closeMediaGallery()">&times;</button></div>
  <div class="media-gallery-grid" id="media-gallery-grid"></div>
</div>
{MODAL_HTML}
{INLINE_JS}
<script>window._chatPages={json.dumps(page_htmls, ensure_ascii=False)};window._currentSlug='{chat_slug}';window._totalPages={total_pages};</script>
<script>
window._chatIndex={search_json};
function _goToSearchResult(slug,page,mid){{
  if(slug===window._currentSlug){{
    if(window._scrollToMsg)window._scrollToMsg(mid,page);
    else{{
      var el=document.getElementById(mid);
      if(el)el.scrollIntoView({{behavior:'smooth',block:'center'}});
    }}
  }}else{{
    location.href=slug+'.html?page='+page+'&msg='+mid;
  }}
}}
document.getElementById('global-search-btn').addEventListener('click',function(){{
  var q=document.getElementById('search-input').value.trim().toLowerCase();
  var res=document.getElementById('search-results');
  if(!q){{res.innerHTML='';return;}}
  var all=window._chatIndex||[];var html='';var total=0;
  for(var i=0;i<all.length;i++){{
    var chat=all[i];var matches=[];
    for(var j=0;j<chat.messages.length;j++){{
      var m=chat.messages[j];
      if((m.content||'').toLowerCase().indexOf(q)!==-1||(m.sender||'').toLowerCase().indexOf(q)!==-1)matches.push(m);
    }}
    if(matches.length>0){{
      total+=matches.length;
      html+='<div class="search-chat-group"><div class="search-chat-name">'+chat.name+' ('+matches.length+')</div>';
      for(var k=0;k<matches.length;k++){{
        var m=matches[k];
        html+='<div class="search-result" data-slug="'+chat.slug+'" data-page="'+m.page+'" data-mid="'+m.mid+'">';
        html+='<span class="search-date">'+m.date_str+'</span> ';
        html+='<span class="search-sender">'+m.sender+':</span> ';
        html+='<span class="search-text">'+m.content.substring(0,120)+'</span></div>';
      }}
      html+='</div>';
    }}
  }}
  if(total===0)res.innerHTML='<div class="search-info">Sonuc bulunamadi <button class="search-close" data-search-close="1">&times;</button></div>';
  else res.innerHTML='<div class="search-info"><button class="search-close" data-search-close="1">&times;</button>'+total+' sonuc bulundu</div>'+html;
}});
document.getElementById('search-input').addEventListener('keydown',function(e){{
  if(e.key==='Enter')document.getElementById('global-search-btn').click();
}});
document.getElementById('search-results').addEventListener('click',function(e){{
  if(e.target.closest('[data-search-close]')){{
    document.getElementById('search-results').innerHTML='';
    return;
  }}
  var el=e.target.closest('.search-result');
  if(!el)return;
  _goToSearchResult(el.dataset.slug,parseInt(el.dataset.page,10),el.dataset.mid);
}});
</script>
<script>
function openMediaGallery(){{
  var grid=document.getElementById('media-gallery-grid');
  var items=document.querySelectorAll('[data-modal-src]');
  var html='';
  for(var i=0;i<items.length;i++){{
    var el=items[i];
    var src=el.getAttribute('data-modal-src');
    var type=el.getAttribute('data-modal-type')||'image';
    var cap=el.getAttribute('data-modal-caption')||'';
    if(type==='audio'){{
      html+='<div class="media-gallery-item" style="background:#1a1d25;display:flex;align-items:center;justify-content:center;font-size:40px" onclick="openModalAt('+i+')">&#127925;<div class="mg-label">'+cap+'</div></div>';
    }}else if(type==='video'){{
      html+='<div class="media-gallery-item" onclick="openModalAt('+i+')"><video src="'+src+'" preload="metadata" muted playsinline></video><div class="mg-play">&#9654;</div><div class="mg-label">'+cap+'</div></div>';
    }}else{{
      html+='<div class="media-gallery-item" onclick="openModalAt('+i+')"><img src="'+src+'" loading="lazy"><div class="mg-label">'+cap+'</div></div>';
    }}
  }}
  grid.innerHTML=html;
  document.getElementById('media-gallery').classList.add('active');
}}
function closeMediaGallery(){{document.getElementById('media-gallery').classList.remove('active');}}
function openModalAt(i){{
  closeMediaGallery();
  if(window._showModal)window._showModal(i);
}}
document.addEventListener('keydown',function(e){{if(e.key==='Escape')closeMediaGallery();}});
</script>
{pager_js}
{MODAL_JS}{THEME_JS}
<script>
(function(){{
  var params=new URLSearchParams(location.search);
  var msgId=params.get('msg');
  if(!msgId)return;
  setTimeout(function(){{
    var el=document.getElementById(msgId);
    if(!el)return;
    var msgs=document.getElementById('messages');
    if(msgs){{
      var top=el.getBoundingClientRect().top-msgs.getBoundingClientRect().top+msgs.scrollTop-80;
      msgs.scrollTo({{top:top,behavior:'smooth'}});
    }}
    el.classList.remove('msg-highlight');
    void el.offsetWidth;
    el.classList.add('msg-highlight');
    setTimeout(function(){{el.classList.remove('msg-highlight');}},2000);
  }},300);
}})();
</script>
</body></html>'''


def build_sidebar_list(active_chat, all_chat_names=None):
    sidebar = ''
    if all_chat_names is None:
        all_chat_names = []
    for name in sorted(all_chat_names):
        slug = name_to_slug(name)
        active = ' active' if name == active_chat else ''
        initial = name[0].upper() if name else '?'
        url = f'{slug}.html'
        sidebar += (f'<a class="chat-item{active}" href="{url}" data-name="{esc(name)}">'
                    f'<div class="avatar">{esc(initial)}</div>'
                    f'<div class="chat-info"><div class="chat-name">{esc(name)}</div>'
                    f'<div class="chat-preview">Sohbeti ac</div></div></a>\n')
    return sidebar


def render_message(msg, media_map, chat_name, msg_id=None):
    mtype = msg['type']
    content = msg['content']
    sender = msg['sender']
    date_str = msg['date_str']
    is_system = mtype == 'system'
    if is_system:
        return f'<div class="msg-system">{esc(content)}</div>\n'
    is_sent = (sender == 'Ozan')
    cls = 'sent' if is_sent else 'received'
    if mtype == 'empty':
        sender_html = f'<div class="msg-sender">{esc(sender)}</div>' if sender else ''
        _id_attr = f' id="{msg_id}"' if msg_id else ''
        return (f'<div class="msg-bubble {cls}"{_id_attr} style="opacity:.55">'
                f'{sender_html}'
                f'<div class="msg-empty">Bozuk mesaj / tek seferlik goruntulenen medya</div>'
                f'<div class="msg-time">{esc(date_str)}</div></div>\n')
    bubble_content = ''
    _media_counter = getattr(render_message, '_mc', 0) + 1
    render_message._mc = _media_counter
    _mid = f'mm-{_media_counter}'
    if mtype in ('image', 'video'):
        fname, _ = extract_media_filename(content)
        if fname:
            fpath = f'../media/{urlpath(chat_name)}/{urlpath(fname)}'
            if mtype == 'video':
                bubble_content = (f'<div class="msg-media" id="{_mid}" data-modal-src="{fpath}" data-modal-type="video">'
                                  f'<video src="{fpath}" preload="metadata" controls playsinline></video></div>')
            else:
                bubble_content = (f'<div class="msg-media" id="{_mid}" data-modal-src="{fpath}" data-modal-type="image">'
                                  f'<img src="{fpath}" loading="lazy" alt="medya"></div>')
        else:
            bubble_content = f'<div class="msg-text">{esc(content)}</div>\n'
    elif mtype == 'sticker':
        fname, _ = extract_media_filename(content)
        if fname:
            fpath = f'../media/{urlpath(chat_name)}/{urlpath(fname)}'
            bubble_content = (f'<div class="msg-sticker" id="{_mid}" data-modal-src="{fpath}" data-modal-type="image" '
                              f'data-modal-caption="{esc(fname)}">'
                              f'<img src="{fpath}" loading="lazy" alt="sticker"></div>\n')
        else:
            bubble_content = f'<div class="msg-text">{esc(content)}</div>\n'
    elif mtype == 'audio':
        fname, _ = extract_media_filename(content)
        if fname:
            fpath = f'../media/{urlpath(chat_name)}/{urlpath(fname)}'
            bubble_content = (f'<div class="msg-audio" id="{_mid}" data-modal-src="{fpath}" data-modal-type="audio" '
                              f'data-modal-caption="{esc(fname)}">'
                              f'<audio src="{fpath}" controls preload="metadata"></audio>'
                              f'<div style="font-size:11px;color:#667;margin-top:2px">{esc(fname)}</div>'
                              f'</div>\n')
        else:
            bubble_content = f'<div class="msg-text">{esc(content)}</div>\n'
    elif mtype == 'document':
        fname, _ = extract_media_filename(content)
        if fname:
            fpath = f'../media/{urlpath(chat_name)}/{urlpath(fname)}'
            bubble_content = (f'<a class="msg-file" href="{fpath}" target="_blank">'
                              f'<span class="file-icon">&#128196;</span>'
                              f'<div class="file-info"><div class="file-name">{esc(fname)}</div>'
                              f'<div class="file-size">Dosyayi ac</div></div></a>\n')
        else:
            bubble_content = f'<div class="msg-text">{esc(content)}</div>\n'
    else:
        bubble_content = f'<div class="msg-text">{esc(content)}</div>\n'
    sender_html = f'<div class="msg-sender">{esc(sender)}</div>' if sender else ''
    _id_attr = f' id="{msg_id}"' if msg_id else ''
    return (f'<div class="msg-bubble {cls}"{_id_attr}>'
            f'{sender_html}{bubble_content}'
            f'<div class="msg-time">{esc(date_str)}</div></div>\n')


# ── Ana is akisi ────────────────────────────────────────────────
def load_existing_chats():
    """Synceddata icindeki mevcut sohbetlugeri yukle."""
    existing = {}
    for f in HTML_DIR.glob('*.html'):
        if f.name == 'index.html':
            continue
        slug = f.stem
        existing[slug] = {'html_path': f, 'slug': slug}
    return existing


def extract_messages_from_pages(pages):
    """HTML sayfa dizilerinden mesaj listesini cikar (tum tur mesajlari)."""
    import html as _html
    from urllib.parse import unquote as _unquote
    msgs = []
    for page_html in pages:
        for m in re.finditer(
            r'<div class="msg-date-divider"><span>([^<]+)</span></div>'
            r'|<div class="msg-bubble (received|sent)"(?:\s[^>]*)?>'
            r'(.*?)</div>\s*'
            r'<div class="msg-time">([^<]+)</div></div>',
            page_html, re.DOTALL
        ):
            if m.group(1):
                continue
            sender_html = m.group(2)
            bubble_inner = m.group(3)
            time_str = m.group(4).strip()
            sender = ''
            sm = re.search(r'<div class="msg-sender">([^<]+)</div>', bubble_inner)
            if sm:
                sender = _html.unescape(sm.group(1).strip())
            content = ''
            msg_type = 'text'
            # msg-text
            tm = re.search(r'<div class="msg-text">(.*?)</div>', bubble_inner, re.DOTALL)
            if tm:
                content = _html.unescape(tm.group(1).strip())
                msg_type = classify_message(content)
            # msg-media (image/video)
            mm = re.search(r'<div class="msg-media"[^>]*data-modal-src="([^"]*)"[^>]*data-modal-type="(image|video)"', bubble_inner)
            if mm:
                fpath = _unquote(mm.group(1).split('/')[-1])
                content = f'{fpath} (dosya ekli)'
                msg_type = mm.group(2)
            # msg-sticker
            sm2 = re.search(r'<div class="msg-sticker"[^>]*data-modal-src="([^"]*)"', bubble_inner)
            if sm2:
                fpath = _unquote(sm2.group(1).split('/')[-1])
                content = f'{fpath} (dosya ekli)'
                msg_type = 'sticker'
            # msg-audio
            am = re.search(r'<div class="msg-audio"[^>]*data-modal-src="([^"]*)"', bubble_inner)
            if am:
                fpath = _unquote(am.group(1).split('/')[-1])
                content = f'{fpath} (dosya ekli)'
                msg_type = 'audio'
            # msg-file
            fm = re.search(r'<a class="msg-file"[^>]*href="([^"]*)"', bubble_inner)
            if fm:
                fpath = _unquote(fm.group(1).split('/')[-1])
                content = f'{fpath} (dosya ekli)'
                msg_type = 'document'
            # msg-empty
            em = re.search(r'<div class="msg-empty">', bubble_inner)
            if em:
                content = ''
                msg_type = 'empty'
            try:
                dt = datetime.strptime(time_str, '%d.%m.%Y %H:%M')
            except ValueError:
                dt = None
            msgs.append({
                'date': dt,
                'date_str': time_str,
                'sender': sender,
                'content': content,
                'type': msg_type,
            })
    return msgs


def merge_messages(old_messages, new_messages):
    """Eski ve yeni mesajlari birlestir (tekrarlari onle)."""
    seen = set()
    merged = []
    for m in old_messages:
        key = (m.get('date_str', ''), m.get('sender', ''), m.get('content', '')[:80])
        if key not in seen:
            seen.add(key)
            merged.append(m)
    for m in new_messages:
        key = (m.get('date_str', ''), m.get('sender', ''), m.get('content', '')[:80])
        if key not in seen:
            seen.add(key)
            merged.append(m)
    merged.sort(key=lambda m: m.get('date') or datetime.min)
    return merged


def main():
    backup_before_changes()
    safe_print('WhatsApp verileri taraniyor...')
    chat_dirs = find_chat_dirs(NEWDATA_DIR)
    existing = load_existing_chats()

    safe_print(f'  newdata icinde {len(chat_dirs)} sohbet bulundu.')
    safe_print(f'  synceddata icinde {len(existing)} mevcut sohbet.')
    all_chat_names = list(chat_dirs.keys())
    all_chats = []

    for chat_name, info in sorted(chat_dirs.items()):
        safe_print(f'  Isleniyor: {chat_name}')
        chat_dir = info['dir']
        txt_path = info['txt']
        new_messages = parse_chat_file(txt_path)
        slug = name_to_slug(chat_name)
        new_media_map = copy_media(chat_dir, chat_name, MEDIA_DIR)

        if slug in existing:
            safe_print(f'    -> Guncelleme: mevcut sohbet birlestiriliyor')
            # Eski medya haritasini koru, yeni medyalarla birlestir
            old_media_dir = MEDIA_DIR / chat_name
            old_media_map = {}
            if old_media_dir.is_dir():
                for f in old_media_dir.iterdir():
                    if f.is_file():
                        old_media_map[f.name] = f'media/{chat_name}/{f.name}'
            merged_media = {**old_media_map, **new_media_map}
            # ONCELIK: JSON'dan yukle (guvenilir)
            old_data = load_chat_json(slug)
            if old_data:
                old_messages = old_data['messages']
                safe_print(f'    -> JSONdan {len(old_messages)} mesaj yuklendi')
            else:
                # Fallback: HTML extraction (legacy)
                old_html_path = existing[slug]['html_path']
                old_html_text = old_html_path.read_text(encoding='utf-8')
                def _extract_json_array(html_text, var_name):
                    marker = f'window.{var_name}='
                    idx = html_text.find(marker)
                    if idx < 0:
                        return None
                    start = idx + len(marker)
                    decoder = json.JSONDecoder()
                    try:
                        obj, _ = decoder.raw_decode(html_text, start)
                        return obj if isinstance(obj, list) else None
                    except (json.JSONDecodeError, ValueError):
                        return None
                old_pages_data = _extract_json_array(old_html_text, '_chatPages')
                old_messages = extract_messages_from_pages(old_pages_data) if old_pages_data else []
                safe_print(f'    -> Eski HTMLden {len(old_messages)} mesaj cikarildi (legacy)')
            merged_messages = merge_messages(old_messages, new_messages)
            safe_print(f'    -> Birlestirilmis: {len(merged_messages)} mesaj')
            save_chat_json(chat_name, slug, merged_messages, merged_media)
            pages = split_messages_into_pages(merged_messages)
            all_chats.append({
                'name': chat_name, 'slug': slug,
                'message_count': len(merged_messages),
                'media_count': len(merged_media),
                'messages': merged_messages,
                'media_map': merged_media,
                'pages': pages,
            })
        else:
            safe_print(f'    -> Yeni sohbet olusturuluyor')
            save_chat_json(chat_name, slug, new_messages, new_media_map)
            pages = split_messages_into_pages(new_messages)
            all_chats.append({
                'name': chat_name, 'slug': slug,
                'message_count': len(new_messages),
                'media_count': len(new_media_map),
                'messages': new_messages,
                'media_map': new_media_map,
                'pages': pages,
            })

    # newdata'da olmayan eski sohbetleri koru (silme!)
    for slug, info in existing.items():
        slug_found = any(c['slug'] == slug for c in all_chats)
        if not slug_found:
            safe_print(f'  Korunuyor: {slug} (newdata\'da yok ama mevcut)')
            try:
                # ONCELIK: JSON'dan yukle
                old_json = load_chat_json(slug)
                if old_json:
                    chat_display_name = old_json['name']
                    old_messages = old_json['messages']
                    old_media = old_json.get('media_map', {})
                    pages = split_messages_into_pages(old_messages) if old_messages else None
                    all_chats.append({
                        'name': chat_display_name, 'slug': slug,
                        'message_count': len(old_messages),
                        'media_count': len(old_media),
                        'messages': old_messages,
                        'media_map': old_media,
                        'pages': pages,
                    })
                else:
                    # Fallback: HTML extraction (legacy)
                    old_html = info['html_path'].read_text(encoding='utf-8')
                    import re as _re
                    title_m = _re.search(r'<h3(?:\s[^>]*)?>([^<]+)</h3>', old_html)
                    chat_display_name = title_m.group(1).strip() if title_m else slug.replace('_', ' ')
                    def _extract_json_array(html, var_name):
                        marker = f'window.{var_name}='
                        idx = html.find(marker)
                        if idx < 0:
                            return None
                        start = idx + len(marker)
                        decoder = json.JSONDecoder()
                        try:
                            obj, _ = decoder.raw_decode(html, start)
                            return obj if isinstance(obj, list) else None
                        except (json.JSONDecodeError, ValueError):
                            return None
                    page_htmls_old = _extract_json_array(old_html, '_chatPages')
                    old_ci = _extract_json_array(old_html, '_chatIndex')
                    old_search_entry = None
                    if old_ci:
                        for entry in old_ci:
                            if entry.get('slug') == slug:
                                old_search_entry = entry
                                break
                    all_chats.append({
                        'name': chat_display_name, 'slug': slug,
                        'message_count': 0, 'media_count': 0,
                        'messages': [], 'media_map': {},
                        'pages': None,
                        'old_page_htmls': page_htmls_old,
                        'old_search': old_search_entry,
                    })
            except Exception as e:
                safe_print(f'  UYARI: {slug} korunamadi: {e}')

    # Tum sohbet isimlerini topla (yeni + mevcut)
    all_chat_names_final = [c['name'] for c in all_chats]

    # Global search index (butun sohbetler — yeni + mevcut)
    search_index = []
    for c in all_chats:
        if c.get('old_search'):
            search_index.append(c['old_search'])
            continue
        pages = c.get('pages') or [c['messages']]
        msg_page_map = []
        for pi, page_msgs in enumerate(pages):
            for mi, m in enumerate(page_msgs):
                msg_page_map.append({'date_str': m['date_str'], 'sender': m['sender'], 'content': m['content'][:150], 'page': pi + 1, 'idx': mi, 'mid': f'msg-{pi+1}-{mi}'})
        search_index.append({
            'name': c['name'],
            'url': f'{c["slug"]}.html',
            'slug': c['slug'],
            'total_pages': len(pages),
            'messages': msg_page_map,
        })
    # Build HTML for each chat with embedded search data
    for c in all_chats:
        html_content = build_chat_page(c['name'], c['messages'], c['media_map'], c['slug'], search_data=search_index, pages=c.get('pages'), pre_rendered_pages=c.get('old_page_htmls'))
        html_path = HTML_DIR / f'{c["slug"]}.html'
        html_path.write_text(html_content, encoding='utf-8')
    index_html = build_index(all_chat_names_final)
    (SYNCED_DIR / 'index.html').write_text(index_html, encoding='utf-8')
    (SYNCED_DIR / 'search_index.json').write_text(json.dumps(search_index, ensure_ascii=False), encoding='utf-8')
    safe_print(f'\n===== TAMAMLANDI =====')
    safe_print(f'Sohbet sayisi: {len(all_chats)}')
    for c in all_chats:
        safe_print(f'  {c["name"]}: {c["message_count"]} mesaj, {c["media_count"]} medya')
    safe_print(f'Cikti: {SYNCED_DIR}')


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        err_path = BASE_DIR / '__pycache__' / 'last_error.log'
        err_path.parent.mkdir(exist_ok=True)
        import traceback
        with open(err_path, 'w', encoding='utf-8') as f:
            f.write(traceback.format_exc())
        safe_print(f'HATA: {e}')
        safe_print(f'Log: {err_path}')
        sys.exit(1)
