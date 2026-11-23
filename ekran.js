// Videoyu başka bir ekrana tam ekran basma (HDMI / projeksiyon / LED işlemcisi).
// Ekranı her zaman kullanıcı seçer (kendiliğinden hiçbir ekrana basılmaz). Chrome / Edge ilk seferde bir kez
// "pencere yönetimi" izni sorar. Sahne ekranı hep siyah durur; yalnız setlist videolu şarkıyı ÇALARKEN görüntü
// gelir. Varsayılan görsel seçildiyse video yokken o görünür. Ses her zaman setlistten gelir.
let SAHNE_W=null;
function _ekranStil(){if(document.getElementById('ekr_stil'))return;const st=document.createElement('style');st.id='ekr_stil';st.textContent=`
#ekr_m{position:fixed;inset:0;background:#000a;z-index:9999;display:grid;place-items:center;font-family:"Segoe UI",Arial,sans-serif}
#ekr_m .k{background:#161616;border:1px solid #333;border-radius:6px;padding:16px 18px;min-width:360px;max-width:560px;color:#ddd}
#ekr_m h3{margin:0 0 10px;font-size:15px;font-weight:600}
#ekr_m .e{display:block;width:100%;text-align:left;margin:6px 0;padding:9px 12px;background:#222;border:1px solid #3a3a3a;color:#eee;border-radius:4px;cursor:pointer;font-size:14px}
#ekr_m .e:hover{border-color:#e2be3c}#ekr_m .e small{color:#888;margin-left:6px}
#ekr_m .g{display:flex;align-items:center;gap:8px;margin-top:12px;padding-top:12px;border-top:1px solid #2a2a2a;font-size:13px;flex-wrap:wrap}
#ekr_m .g img{height:44px;max-width:90px;object-fit:contain;background:#000;border:1px solid #333}
#ekr_m button.b{background:#222;border:1px solid #3a3a3a;color:#ddd;border-radius:4px;padding:5px 10px;cursor:pointer}
#ekr_m .not{color:#999;font-size:12px;margin-top:8px;line-height:1.4}#ekr_m .alt{display:flex;justify-content:flex-end;gap:8px;margin-top:12px}`;document.head.appendChild(st)}
function _gorsel(){try{return localStorage.getItem('sahne_gorsel')||''}catch(e){return ''}}
function _gorselKaydet(dosya,bitti){const im=new Image();im.onload=()=>{const k=Math.min(1,1920/im.width,1080/im.height);const c=document.createElement('canvas');
  c.width=Math.round(im.width*k);c.height=Math.round(im.height*k);c.getContext('2d').drawImage(im,0,0,c.width,c.height);
  try{localStorage.setItem('sahne_gorsel',c.toDataURL('image/jpeg',0.9))}catch(e){alert('Görsel kaydedilemedi (çok büyük olabilir).')}URL.revokeObjectURL(im.src);bitti()};
  im.onerror=()=>alert('Bu görsel açılamadı.');im.src=URL.createObjectURL(dosya)}
// exe'nin kendi sahne penceresi (Edge/Chrome uygulama penceresi, kiosk, hep üstte). Yoksa eski usul tarayıcı açılır penceresi.
async function _sahneDurum(){try{return await (await fetch('/api/sahne/durum',{cache:'no-store'})).json()}catch(e){return {destek:false,acik:false}}}
async function _sahnePost(yol,v){try{const r=await fetch('/api/sahne/'+yol,{method:'POST',body:JSON.stringify(v||{})});return await r.json()}catch(e){return {ok:false,hata:String(e)}}}
async function _sahneAc(ek){
  if(ek){const d=await _sahneDurum();if(d.destek){
    const j=await _sahnePost('ac',{x:ek.left,y:ek.top,w:ek.width,h:ek.height,gorsel:_gorsel()});
    if(j.ok){try{if(SAHNE_W&&!SAHNE_W.closed)SAHNE_W.close()}catch(e){}SAHNE_W=null;return}
    alert('Sahne penceresi açılamadı ('+(j.hata||'?')+'). Tarayıcı penceresiyle açılıyor.')}}
  _sahneAcTarayici(ek)}
function _sahneAcTarayici(ek){
  const o=ek?`left=${ek.availLeft},top=${ek.availTop},width=${ek.availWidth},height=${ek.availHeight}`:'width=960,height=560';
  const w=window.open('/video?tam=1','mavideo','popup,'+o+(ek?',fullscreen':''));
  if(!w){alert('Tarayıcı açılır pencereyi engelledi: adres çubuğundaki simgeden bu sayfaya açılır pencere izni ver, sonra tekrar bas.');return}
  try{if(ek){w.moveTo(ek.availLeft,ek.availTop);w.resizeTo(ek.availWidth,ek.availHeight)}}catch(e){}
  SAHNE_W=w;w.focus();
}
async function ekranaBagla(){
  _ekranStil();let d=null,hata='';const sd=await _sahneDurum();
  if(!('getScreenDetails' in window))hata='Bu tarayıcı ekranları listeleyemiyor (Chrome ya da Edge kullan). "Pencere aç" ile açıp pencereyi istediğin ekrana sürükle, bir kez tıkla: tam ekran.';
  else{try{d=await window.getScreenDetails()}catch(e){hata='Ekranları görmek için tarayıcının "pencere yönetimi" iznini ver (adres çubuğundaki simge), sonra tekrar bas. Ya da "Pencere aç" ile açıp elle sürükle.'}}
  const m=document.createElement('div');m.id='ekr_m';
  const ekr=d?d.screens:[];
  const acik=(SAHNE_W&&!SAHNE_W.closed)||sd.acik;
  m.innerHTML=`<div class="k"><h3>Video hangi ekrana basılsın?</h3>
    ${ekr.map((s,i)=>`<button class="e" data-i="${i}">${(s.label||'Ekran '+(i+1)).replace(/</g,'&lt;')}<small>${s.width}×${s.height}${s===d.currentScreen?' · bu ekran (kontrol ekranın)':''}</small></button>`).join('')}
    ${hata?`<div class="not">${hata}</div><button class="e" data-i="-1">Pencere aç (elle sürüklerim)</button>`:''}
    ${d&&ekr.length<2?'<div class="not">İkinci ekran görünmüyor. HDMI takılı mı, Windows\'ta Win+P ile "Genişlet" seçili mi?</div>':''}
    <div class="g">Video yokken: <img id="ekr_img" style="display:none"><span id="ekr_siyah">siyah</span>
      <button class="b" id="ekr_sec">Görsel seç…</button><button class="b" id="ekr_kald">Siyah olsun</button><input type="file" id="ekr_dosya" accept="image/*" hidden></div>
    <div class="not">Sahne ekranı hep siyah (ya da seçtiğin görsel) durur. Setlist videolu şarkıyı çalarken görüntü gelir, durunca yine siyaha döner. Fare imleci orada görünmez, tıklamak bir şey yapmaz.${sd.destek?' Sahne exe\'nin kendi penceresinde açılır: tam ekran ve hep üstte, başka program üstüne çıkamaz. Kapatmak için buradan "Sahneyi kapat".':' Çıkmak: o ekranda Esc ya da buradan "Sahneyi kapat".'}</div>
    <div class="alt">${acik?'<button class="b" id="ekr_kapat">Sahneyi kapat</button>':''}<button class="b" id="ekr_vaz">Vazgeç</button></div></div>`;
  document.body.appendChild(m);
  const kapa=()=>m.remove();
  const gGoster=()=>{const g=_gorsel(),im=m.querySelector('#ekr_img');im.style.display=g?'':'none';if(g)im.src=g;m.querySelector('#ekr_siyah').style.display=g?'none':''};gGoster();
  m.querySelector('#ekr_sec').onclick=()=>m.querySelector('#ekr_dosya').click();
  m.querySelector('#ekr_dosya').onchange=e=>{const f=e.target.files[0];if(f)_gorselKaydet(f,()=>{gGoster();_sahnePost('gorsel',{gorsel:_gorsel()})})};
  m.querySelector('#ekr_kald').onclick=()=>{try{localStorage.removeItem('sahne_gorsel')}catch(e){}gGoster();_sahnePost('gorsel',{gorsel:''})};
  m.querySelector('#ekr_vaz').onclick=kapa;m.addEventListener('click',e=>{if(e.target===m)kapa()});
  const kb=m.querySelector('#ekr_kapat');if(kb)kb.onclick=()=>{try{if(SAHNE_W)SAHNE_W.close()}catch(e){}SAHNE_W=null;_sahnePost('kapat');kapa()};
  m.querySelectorAll('.e').forEach(b=>b.onclick=()=>{const i=+b.dataset.i;kapa();_sahneAc(i>=0?ekr[i]:null)});
}
