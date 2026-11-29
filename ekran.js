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
/* engellemeyen uyarı (alert sayfayı durduruyordu): sağ altta 15 sn durur, tıklayınca kapanır */
function _sahneUyari(m){const d=document.createElement('div');d.textContent=m;d.title='Tıkla: kapat';d.style.cssText='position:fixed;right:12px;bottom:12px;z-index:99999;max-width:420px;background:#2a1a00;border:1px solid #e8c547;color:#f3e2a0;padding:10px 12px;border-radius:5px;font:13px "Segoe UI",Arial,sans-serif;cursor:pointer;user-select:text';d.onclick=()=>d.remove();document.body.appendChild(d);setTimeout(()=>d.remove(),15000)}
async function _sahneAc(ek){
  if(ek&&screen&&Math.abs((ek.left||0)-(screen.availLeft??screen.left??0))<4&&Math.abs((ek.top||0)-(screen.availTop??screen.top??0))<40&&
     !confirm('Bu ekran şu an kullandığın ekran: sahne her şeyin üstünde tam ekran açılır.\nKapatmak için sahnedeyken Esc\'ye İKİ kez bas.\nDevam edilsin mi?'))return;
  if(ek){const d=await _sahneDurum();if(d.destek){
    const j=await _sahnePost('ac',{x:ek.left,y:ek.top,w:ek.width,h:ek.height,gorsel:_gorsel()});
    if(j.ok){try{if(SAHNE_W&&!SAHNE_W.closed)SAHNE_W.close()}catch(e){}SAHNE_W=null;
      setTimeout(async()=>{const s2=await _sahneDurum();const t=s2.teshis||{};if(!(t.pencere>0&&t.ustte))_sahneUyari('Sahne penceresi açıldı ama '+(t.pencere>0?'hep üstte yapılamadı':'bulunamadı')+'. ('+(t.aciklama||'')+') Bu mesajı Claude\'a yaz.')},6000);return}
    alert('Sahne penceresi açılamadı ('+(j.hata||'?')+'). Tarayıcı penceresiyle açılıyor.')}}
  _sahneAcTarayici(ek)}
// teşhis: exe'nin sahne penceresi bulundu mu, hep üstte mi (sorun olursa kullanıcı tek bakışta söyleyebilsin)
function _sahneTeshisYazi(sd,tarayici){const t=sd.teshis||{};
  if(tarayici&&!sd.acik)return '<div class="not" style="color:#e8c547">Durum: sahne TARAYICI penceresinde açık (hep üstte değil).</div>';
  if(!sd.acik&&!t.istek)return sd.destek?'':'<div class="not">Durum: Edge / Chrome bulunamadı, sahne tarayıcı penceresinde açılır (hep üstte olamaz).</div>';
  const ok=t.pencere>0&&t.ustte;
  return `<div class="not" style="color:${ok?'#6fd89a':'#e86a6a'}">Durum: exe sahne penceresi ${t.pencere>0?'bulundu ('+t.pencere+')':'bulunamadı'} · hep üstte: ${t.ustte?'evet':'HAYIR'}${t.aciklama?' · '+t.aciklama:''}</div>`}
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
    ${_sahneTeshisYazi(sd,SAHNE_W&&!SAHNE_W.closed)}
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

// ---- Sütun genişliği: başlık hücresinin sağ kenarından sürükle (çift tık: varsayılan). Kalıcı (tarayıcıda).
// kap: CSS değişkenlerinin yazıldığı kutu; cs: [{el, v:'--degisken', def, min, max}]
function sutunlar(kap,anahtar,cs){let ls={};try{ls=JSON.parse(localStorage.getItem('sut_'+anahtar)||'{}')}catch(e){}
  const kaydet=()=>{try{localStorage.setItem('sut_'+anahtar,JSON.stringify(ls))}catch(e){}};
  if(!document.getElementById('sut_stil')){const st=document.createElement('style');st.id='sut_stil';
    st.textContent='.sutayr{position:absolute;right:-4px;top:0;bottom:0;width:9px;cursor:col-resize;z-index:3}.sutayr:hover,.sutayr.on{background:linear-gradient(90deg,transparent 3px,#e8c547 3px,#e8c547 5px,transparent 5px)}'
      +'.kisayr{height:7px;cursor:row-resize;flex:0 0 7px;background:linear-gradient(transparent 2px,#333 2px,#333 4px,transparent 4px)}.kisayr:hover,.kisayr.on{background:linear-gradient(transparent 2px,#e8c547 2px,#e8c547 4px,transparent 4px)}';
    document.head.appendChild(st)}
  cs.forEach(c=>{kap.style.setProperty(c.v,(ls[c.v]??c.def)+'px');if(!c.el)return;
    if(getComputedStyle(c.el).position==='static')c.el.style.position='relative';
    const h=document.createElement('span');h.className='sutayr';h.title='Sürükle: genişlet / daralt · çift tık: varsayılan';if(c.sol){h.style.left='-5px';h.style.right='auto'}c.el.appendChild(h);
    h.addEventListener('pointerdown',e=>{e.preventDefault();e.stopPropagation();h.classList.add('on');const x0=e.clientX,w0=ls[c.v]??c.def;
      const mv=ev=>{const w=Math.round(Math.max(c.min??20,Math.min(c.max??700,w0+(c.sol?x0-ev.clientX:ev.clientX-x0))));ls[c.v]=w;kap.style.setProperty(c.v,w+'px')};
      const up=()=>{h.classList.remove('on');removeEventListener('pointermove',mv);removeEventListener('pointerup',up);kaydet()};
      addEventListener('pointermove',mv);addEventListener('pointerup',up)});
    h.addEventListener('click',e=>e.stopPropagation());
    h.addEventListener('dblclick',e=>{e.stopPropagation();delete ls[c.v];kap.style.setProperty(c.v,c.def+'px');kaydet()})})}
// ---- Oranlı sütunlar (setlist): tablo panelin tamamını kaplar, sütunlar yüzde olarak tutulur.
// İki sütun arasındaki çizgiyi sürükleyince yalnız o iki komşu sütun değişir (çizgi fareyle birlikte gider).
// Panel genişleyip daralınca bütün sütunlar aynı oranda genişler / daralır. Çift tık: varsayılan. Kalıcı.
// cs: her sütun için {def: varsayılan px, min: en az px}
function oranliSutunlar(tablo,anahtar,cs){
  if(!document.getElementById('sut_stil'))sutunlar(document.body,'_',[]);
  const th=[...tablo.querySelectorAll('thead th')],top0=cs.reduce((a,c)=>a+c.def,0);
  const varsay=()=>cs.map(c=>c.def/top0);
  let o=null;try{o=JSON.parse(localStorage.getItem('osut_'+anahtar)||'null')}catch(e){}
  if(!Array.isArray(o)||o.length!==cs.length||o.some(x=>!(x>0)))o=varsay();
  const kaydet=()=>{try{localStorage.setItem('osut_'+anahtar,JSON.stringify(o))}catch(e){}};
  tablo.style.tableLayout='fixed';tablo.style.width='100%';tablo.style.minWidth=cs.reduce((a,c)=>a+(c.min||20),0)+'px';
  const uygula=()=>th.forEach((t,i)=>{t.style.width=(o[i]*100).toFixed(3)+'%'});uygula();
  th.forEach((t,i)=>{if(i>=th.length-1)return;
    if(getComputedStyle(t).position==='static')t.style.position='relative';
    const h=document.createElement('span');h.className='sutayr';h.title='Sürükle: genişlet / daralt (yalnız iki komşu sütun değişir) · çift tık: varsayılan';t.appendChild(h);
    h.addEventListener('pointerdown',e=>{e.preventDefault();e.stopPropagation();h.classList.add('on');
      const W=tablo.getBoundingClientRect().width,x0=e.clientX,a0=o[i]*W,b0=o[i+1]*W,ma=cs[i].min||20,mb=cs[i+1].min||20;
      const mv=ev=>{let a=a0+(ev.clientX-x0);a=Math.max(ma,Math.min(a0+b0-mb,a));o[i]=a/W;o[i+1]=(a0+b0-a)/W;uygula()};
      const up=()=>{h.classList.remove('on');removeEventListener('pointermove',mv);removeEventListener('pointerup',up);kaydet()};
      addEventListener('pointermove',mv);addEventListener('pointerup',up)});
    h.addEventListener('click',e=>e.stopPropagation());
    h.addEventListener('dblclick',e=>{e.stopPropagation();o=varsay();uygula();kaydet()})})}
// ---- Kutu yüksekliği: kutunun üst kenarındaki çizgiden yukarı-aşağı sürükle (çift tık: varsayılan). Kalıcı.
// el: boyu değişen kutu; ust: true = tutamaç kutunun üstünde (yukarı çekince büyür)
function yukseklik(el,anahtar,def,ust,govde,komsu){let h0=def;try{h0=+localStorage.getItem('yuk_'+anahtar)||def}catch(e){}
  if(!document.getElementById('sut_stil'))sutunlar(document.body,'_',[]);
  const ayar=v=>{el.style.flex='0 0 '+v+'px';el.style.height=v+'px'};if(h0)ayar(h0);
  const t=document.createElement('div');t.className='kisayr';t.title='Sürükle: büyüt / küçült · çift tık: varsayılan';
  if(ust)el.parentNode.insertBefore(t,el);else el.after(t);
  // sürüklerken: kutu sütuna sığmayacak kadar büyümez (fareyle tutamaç ayrışmaz), iframe'ler fareyi yutmasın diye kapatılır
  const sigdir=v=>{ayar(v);const p=el.parentNode,f=p.scrollHeight-p.clientHeight;if(f>0){v=Math.max(0,v-f);ayar(v)}return v};
  const boyKoy=(x,anh,v)=>{x.style.maxHeight='';x.classList.remove('sigdi');x.style.flex='0 0 '+v+'px';x.style.height=v+'px';if(anh)try{localStorage.setItem('yuk_'+anh,v)}catch(e){}};
  // komsu: tutamacın öbür yanındaki kutu. Tutulan çizgi fareyle gider: yalnız bu kutu ile komşusu değişir, diğer kutular yerinde kalır.
  //   komsu.esnek: komşu kalan yeri dolduran kutu (setlist); komsu.sabit: sürüklerken boyu hiç değişmeyecek kutular [{el,anahtar}]
  const basla=(e,y0)=>{t.classList.add('on');const b0=Math.round(el.getBoundingClientRect().height);
    const K=komsu&&komsu.el&&!komsu.el.classList.contains('katli')&&komsu.el.style.display!=='none'?komsu:null;
    const a0=K?Math.round(K.el.getBoundingClientRect().height):0,minB=komsu&&komsu.minB||40;
    if(K)(K.sabit||[]).forEach(s=>{if(s.el.style.display!=='none'&&!s.el.classList.contains('katli'))boyKoy(s.el,s.anahtar,Math.round(s.el.getBoundingClientRect().height))});
    boyKoy(el,null,b0);
    const ifr=[...document.querySelectorAll('iframe')];ifr.forEach(f=>f.style.pointerEvents='none');
    const mv=ev=>{let d=Math.round(ust?y0-ev.clientY:ev.clientY-y0),v;
      if(K){d=Math.max(-(b0-minB),Math.min(d,a0-(K.min||80)));v=b0+d;boyKoy(el,anahtar,v);if(!K.esnek)boyKoy(K.el,K.anahtar,a0-d)}
      else{v=sigdir(Math.max(0,b0+d));try{localStorage.setItem('yuk_'+anahtar,v)}catch(e){}}};
    const up=()=>{t.classList.remove('on');ifr.forEach(f=>f.style.pointerEvents='');removeEventListener('pointermove',mv);removeEventListener('pointerup',up);removeEventListener('pointercancel',up)};
    addEventListener('pointermove',mv);addEventListener('pointerup',up);addEventListener('pointercancel',up);if(e)mv(e)};
  t.addEventListener('pointerdown',e=>{e.preventDefault();try{t.setPointerCapture(e.pointerId)}catch(x){}basla(null,e.clientY)});
  // pencere başlığından da tutulur: 4 px'ten fazla sürüklenince boy değişir, sürüklemeden bırakınca tık (kıs / aç) olur
  const mt=ust&&el.querySelector(':scope>.mt');
  if(mt){mt.title='Tıkla: kıs / aç · yukarı-aşağı sürükle: büyüt / küçült'}
  if(mt)mt.addEventListener('pointerdown',e=>{if(e.button!==0||e.target.closest('button,select,input,label,a')||el.classList.contains('katli'))return;
    const y0=e.clientY;let oldu=false;
    const bak=ev=>{if(!oldu&&Math.abs(ev.clientY-y0)>4){oldu=true;mt.style.cursor='row-resize';basla(ev,y0)}};
    const bit=()=>{removeEventListener('pointermove',bak);removeEventListener('pointerup',bit);mt.style.cursor='pointer';
      if(oldu){const yut=ev=>{ev.stopPropagation();ev.preventDefault()};addEventListener('click',yut,{capture:true,once:true});setTimeout(()=>removeEventListener('click',yut,{capture:true}),60)}};
    addEventListener('pointermove',bak);addEventListener('pointerup',bit)});
  // govde: pencerenin içinden (ör. video önizlemesinin üstünden) de tutulur. iframe fareyi yuttuğu için üstüne şeffaf bir katman konur
  if(govde){const mb=el.querySelector(':scope>.mb');if(mb){if(getComputedStyle(mb).position==='static')mb.style.position='relative';
    const k=document.createElement('div');k.className='govdeayr';k.title='Yukarı-aşağı sürükle: büyüt / küçült · çift tık: varsayılan';
    k.style.cssText='position:absolute;inset:0;z-index:2;cursor:ns-resize;touch-action:none';mb.appendChild(k);
    k.addEventListener('pointerdown',e=>{if(e.button!==0)return;e.preventDefault();try{k.setPointerCapture(e.pointerId)}catch(x){}basla(null,e.clientY)});
    k.addEventListener('dblclick',()=>t.dispatchEvent(new MouseEvent('dblclick')))}}
  t.addEventListener('dblclick',()=>{try{localStorage.removeItem('yuk_'+anahtar)}catch(e){}el.style.flex='';el.style.height='';if(def)ayar(def)})}
// ---- Pencere başlığına tıkla: kıs / aç (kalıcı). Başlıktaki düğmeler ve seçimler etkilenmez.
function katla(win,anahtar){const mt=win.querySelector(':scope>.mt');if(!mt)return;
  if(!document.getElementById('katla_stil')){const st=document.createElement('style');st.id='katla_stil';
    st.textContent='.mawin.katli>.mb,.mawin.katli>#hata{display:none!important}.mawin.katli{flex:0 0 auto!important;height:auto!important;min-height:0!important}.mawin>.mt .ok{display:inline-block;width:12px;color:#ddd;cursor:pointer}.mawin.katli+.kisayr,.kisayr:has(+.mawin.katli){display:none}.kisayr:has(+[style*="display: none"]){display:none}';
    document.head.appendChild(st)}
  const ok=document.createElement('span');ok.className='ok';mt.prepend(ok);mt.style.cursor='pointer';mt.title='Tıkla: kıs / aç';
  const koy=k=>{win.classList.toggle('katli',k);ok.textContent=k?'▸':'▾'};
  let k=false;try{k=localStorage.getItem('katla_'+anahtar)==='1'}catch(e){}koy(k);
  mt.addEventListener('click',e=>{if(e.target.closest('button,select,input,label,a'))return;k=!win.classList.contains('katli');koy(k);try{localStorage.setItem('katla_'+anahtar,k?'1':'0')}catch(e){}})}

// ---- Arayüz açık mı: ana pencere kapatılınca müzik de dursun (yenilemede durmaz, tarayıcı çökünce de durmaz)
(function(){if(window.top!==window)return;const id=Math.random().toString(36).slice(2,12);
  const de=y=>{try{fetch('/api/ui/'+y,{method:'POST',body:JSON.stringify({id}),keepalive:true}).catch(()=>{})}catch(e){}};
  de('merhaba');setInterval(()=>de('merhaba'),2000);
  addEventListener('pagehide',()=>{try{navigator.sendBeacon('/api/ui/gule',JSON.stringify({id}))}catch(e){de('gule')}})})();
