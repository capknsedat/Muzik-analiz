// Videoyu başka bir ekrana tam ekran basma (HDMI / projeksiyon / LED işlemcisi).
// Chrome / Edge'in "pencere yönetimi" izni ile ekranlar listelenir; ilk seferde tarayıcı bir kez izin sorar.
// Pencere seçilen ekranın tamamını kaplar, imleç ve hiçbir düğme görünmez; ses her zaman setlistten gelir.
async function ekranaBagla(){
  const ac=(ek)=>{
    const o=ek?`left=${ek.availLeft},top=${ek.availTop},width=${ek.availWidth},height=${ek.availHeight}`:'width=960,height=560';
    const w=window.open('/video?tam=1'+(ek?'&ekran='+encodeURIComponent(ek.label||''):''),'mavideo','popup,'+o+(ek?',fullscreen':''));
    if(!w){alert('Tarayıcı açılır pencereyi engelledi: adres çubuğundaki simgeden bu sayfaya açılır pencere izni ver.');return}
    try{if(ek){w.moveTo(ek.availLeft,ek.availTop);w.resizeTo(ek.availWidth,ek.availHeight)}}catch(e){}
    w.focus();
  };
  if(!('getScreenDetails' in window)){ac(null);alert('Bu tarayıcı ekran seçmeyi desteklemiyor (Chrome ya da Edge kullan). Pencereyi ikinci ekrana sürükleyip bir kez tıkla: tam ekran.');return}
  let d;try{d=await window.getScreenDetails()}catch(e){ac(null);alert('Ekranları görmek için tarayıcının "pencere yönetimi" iznini vermen gerekiyor (adres çubuğundaki simge). Şimdilik pencereyi ikinci ekrana sürükleyip bir kez tıkla.');return}
  const ekr=d.screens;
  if(ekr.length<2){ac(null);alert('Bilgisayara bağlı ikinci bir ekran görünmüyor. HDMI\'yi takıp Windows\'ta "Genişlet" (Win+P) seçiliyken tekrar dene.');return}
  const digerleri=ekr.filter(s=>s!==d.currentScreen);
  if(digerleri.length===1){ac(digerleri[0]);return}
  const liste=ekr.map((s,i)=>`${i+1}) ${s.label||'Ekran '+(i+1)} · ${s.width}x${s.height}${s===d.currentScreen?' (bu ekran)':''}`).join('\n');
  const c=prompt('Video hangi ekrana basılsın?\n'+liste,String(ekr.indexOf(digerleri[0])+1));
  const n=parseInt(c,10);if(!n||!ekr[n-1])return;ac(ekr[n-1]);
}
