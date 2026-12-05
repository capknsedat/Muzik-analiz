"""grandMA3'e ağdan canlı komut gönderme (OSC).

MA3'te: Menü > In & Out > OSC: bir satır ekle, bu bilgisayarın ağındaki arayüzü seç, Receive ve
"Receive Command" açık, Port (ör. 8000) ve Prefix (ör. gma3). Program "/<prefix>/cmd" adresine komut yazısı yollar,
MA3 bunu komut satırına yazılmış gibi çalıştırır. Bu kısım henüz gerçek konsolda denenmedi: test düğmesi
her adımın sonucunu MA3'ün komut satırı geri bildirimine (System Monitor) yazar.
"""
import re
import socket
import struct
import threading
import time


def _pad(b):
    return b + b"\x00" * (4 - len(b) % 4)


def osc(adres, *args):
    tip, veri = ",", b""
    for a in args:
        if isinstance(a, bool) or isinstance(a, int):
            tip += "i"
            veri += struct.pack(">i", int(a))
        elif isinstance(a, float):
            tip += "f"
            veri += struct.pack(">f", a)
        else:
            tip += "s"
            veri += _pad(str(a).encode("utf-8"))
    return _pad(adres.encode()) + _pad(tip.encode()) + veri


def osc_coz(p):
    """Test için: (adres, [argümanlar])."""
    def oku_s(i):
        j = p.index(b"\x00", i)
        return p[i:j].decode("utf-8"), (j // 4 + 1) * 4
    adres, i = oku_s(0)
    tip, i = oku_s(i)
    out = []
    for t in tip[1:]:
        if t == "s":
            s, i = oku_s(i)
            out.append(s)
        elif t == "i":
            out.append(struct.unpack(">i", p[i:i + 4])[0]); i += 4
        elif t == "f":
            out.append(struct.unpack(">f", p[i:i + 4])[0]); i += 4
    return adres, out


# MA3'e gönder ilerlemesi (düzenleyicideki çubuk bunu okur): n = konsola giden (uzakta: konsolun onayladığı) komut sayısı
ILERLEME = {"n": 0, "top": 0, "onayli": False, "bitti": True, "ad": ""}
_GONDERIM = threading.Lock()  # aynı anda iki gönderim konsola karışık gitmesin (şarkı değiştirip yeniden gönderince)


class Mesgul(Exception):
    """Önceki MA3 gönderimi daha bitmedi."""


class Baglanti:
    def __init__(self, ip, port=8000, prefix="gma3"):
        self.hedef = (ip, int(port))
        p = (prefix or "").strip("/")
        self.adres = f"/{p}/cmd" if p else "/cmd"
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def komut(self, k):
        self.s.sendto(osc(self.adres, k), self.hedef)

    def paket(self, liste, ara=0.02, sinir=1200):
        """Komutları birkaç Lua paketinde gönderir: konsol Cmd()'leri kendi içinde sırayla, beklemeden çalıştırır.
        Yüzlerce satırlık (piksel piksel) efektlerde OSC'yi boğmaz. Döner: (komut sayısı, paket sayısı)."""
        pk = lua_paketle(liste, sinir)
        for k in pk:
            self.komut(k)
            time.sleep(ara)
        return len(liste), len(pk)

    def komutlar(self, liste, ara=0.06, log=None):
        for k in liste:
            self.komut(k)
            if ILERLEME["top"] and not ILERLEME["onayli"]:
                ILERLEME["n"] += 1
            if log:
                log(k)
            # konsol komutları sırayla işlesin; uzun Lua satırlarında onPC'ye nefes payı (hızlı gelince kayboluyordu)
            time.sleep(ara + (0.12 * len(k) / 1400 if k.startswith("Lua ") else 0))
        return len(liste)


SECIM_SINIR = 1500  # MA3 komut satırı: uzun "Fixture a + b + ..." satırı parçalanır


def secim_bol(liste, sinir=SECIM_SINIR):
    """Çok uzun fikstür seçimi (640 hücrenin tekleri: 3000+ karakter) MA3'te kesilmesin diye birkaç "Fixture ..." satırına
    bölünür; MA3'te seçim birikir (ClearSelection'a kadar), sonuç aynı."""
    out = []
    for x in liste:
        if isinstance(x, str) and x.startswith("Fixture ") and len(x) > sinir and " + " in x:
            parca, cur = x[len("Fixture "):].split(" + "), []
            for q in parca:
                if cur and len(" + ".join(cur + [q])) + 8 > sinir:
                    out.append("Fixture " + " + ".join(cur))
                    cur = []
                cur.append(q)
            if cur:
                out.append("Fixture " + " + ".join(cur))
        else:
            out.append(x)
    return out


_IPTAL = [None]  # süren gönderimi kesen fonksiyon (Live: yeni seçim gelince eskisinin kalanı gitmez)
_ISTEK = {}


def yeni_istek(ad):
    """Live gönderimi: aynı addaki önceki gönderim yarıda kesilir (sedat 5.12: Kinetik'te seçince hemen geçmiyordu)."""
    no = _ISTEK.get(ad, 0) + 1
    _ISTEK[ad] = no
    return lambda: _ISTEK.get(ad) != no


def _iptal():
    f = _IPTAL[0]
    try:
        return bool(f and f())
    except Exception:
        return False


def komutlar_onayli(baglanti, liste, dinle_port=8001, osc_satir=2, ara=0.03, grup=12, bekle=15.0, log=None, ad=None, iptal=None, cubuk=True):
    """Uzak konsola (başka bilgisayar / gerçek konsol) UDP komutları kaybolmadan gider: her `grup` komuttan sonra konsola
    'SendOSC ... /muzik/ack,s,N' yollanır, cevap gelmeden sonraki gruba geçilmez (konsol meşgulken, ör. müzik içe alırken,
    art arda gelen paketler Windows'un UDP tamponunda taşıp kayboluyordu: Alienware'de LEAD sequence'i boş kaldı).
    Cevap `bekle` sn gelmezse o grup bir kez daha gider. Konsol bu bilgisayardaysa (onPC) eski yol: paket kaybolmuyor.
    Dönüş: (gönderilen komut sayısı, not)"""
    if not _GONDERIM.acquire(blocking=iptal is not None, timeout=20 if iptal is not None else -1):  # Live: önceki (kesilen) gönderimin bitmesini bekler
        raise Mesgul(f"önceki gönderim sürüyor ({ILERLEME.get('ad') or 'başka şarkı'}: {ILERLEME['n']}/{ILERLEME['top']}), bitince tekrar gönder")
    try:
        if iptal is not None and iptal():
            return 0, "yeni seçim geldi, bu gönderim atlandı"
        _IPTAL[0] = iptal
        return _komutlar_onayli_kilitli(baglanti, secim_bol(list(liste)), dinle_port, osc_satir, ara, grup, bekle, log, ad, cubuk)
    finally:
        _IPTAL[0] = None
        _GONDERIM.release()


def _komutlar_onayli_kilitli(baglanti, liste, dinle_port, osc_satir, ara, grup, bekle, log, ad, cubuk=True):
    yerel = baglanti.hedef[0] in ("127.0.0.1", "localhost", "::1") or baglanti.hedef[0] in _yerel_ipler()
    ILERLEME.update(n=0, top=len(liste), onayli=False, bitti=False, ad=ad or "")
    if liste and cubuk:
        _ma3_cubuk(baglanti, "ac", top=len(liste))  # MA3 ekranında da: gönderiliyor, dokunmayın
    try:
        return _komutlar_onayli(baglanti, liste, yerel, dinle_port, osc_satir, ara, grup, bekle, log)
    finally:
        ILERLEME["bitti"] = True
        if liste and cubuk:
            try:
                _ma3_cubuk(baglanti, "kapat")
            except Exception:
                pass


def _gruplu_onaysiz(baglanti, liste, ara, grup, log):
    """Onaysız gönderim, ama gruplar halinde: MA3 ekranındaki sayaç her grupta ilerler (onay gelmeyince sayaç 0'da kalıp
    30 sn sonra yanlışlıkla 'GONDERIM YARIDA KALDI' yazıyordu, komutlar ise gidiyordu)."""
    for i in range(0, len(liste), grup):
        if _iptal():
            return i
        baglanti.komutlar(liste[i:i + grup], ara=ara, log=log)
        ILERLEME["n"] = min(len(liste), i + grup)
        if _IPTAL[0] is None:
            _ma3_cubuk(baglanti, "n", n=ILERLEME["n"])
    return len(liste)


def _komutlar_onayli(baglanti, liste, yerel, dinle_port, osc_satir, ara, grup, bekle, log):
    if not liste:
        return 0, ""
    if yerel:  # aynı bilgisayar: paket kaybolmuyor, onaysız; MA3 çubuğu her grupta ilerler
        return _gruplu_onaysiz(baglanti, liste, ara, grup, log), ""
    osc_hazirla(baglanti, dinle_port)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("0.0.0.0", int(dinle_port)))
    except OSError:
        s.close()
        return _gruplu_onaysiz(baglanti, liste, max(ara, 0.12), grup, log), f"{dinle_port} portu dinlenemedi: onaysız ve yavaş gönderildi"
    s.settimeout(0.25)
    sayac = [0]

    def onay(sure):
        sayac[0] += 1
        n = str(sayac[0])
        baglanti.komut(_lua(f"Cmd('SendOSC '..(MZO or {int(osc_satir)})..' \\034/muzik/ack,s,{n}\\034')"))
        bitis = time.monotonic() + sure
        while time.monotonic() < bitis:
            try:
                p, _ = s.recvfrom(65535)
                adres, args = osc_coz(p)
            except socket.timeout:
                continue
            except Exception:
                continue
            if adres.endswith("/muzik/ack") and args and str(args[0]) == n:
                return True
        return False

    try:
        if not (onay(2.0) or onay(2.0) or onay(3.0)):  # kayıplı ağda ilk soru da kaybolabilir: 3 kez sorulur. MA3'te geri OSC satırı (Send açık, bu bilgisayarın IP'si, 8001) yoksa onay hiç gelmez
            return _gruplu_onaysiz(baglanti, liste, max(ara, 0.12), grup, log), \
                "konsoldan onay gelmedi (MA3 In & Out > OSC'de bu bilgisayara Send + Send Command açık satır yok, Enable Output kapalı?): onaysız ve yavaş gönderildi, eksik cue olabilir"
        ILERLEME["onayli"] = True
        HATALAR.clear()
        # Her paket onayı KENDİ İÇİNDE taşır: komutlar + en sonda SendOSC ack tek UDP paketinde (Lua) gider.
        # Eskiden 12 komut ayrı ayrı, onay ayrı paketti: arada kaybolan komut fark edilmiyordu (onay gelince grup tamam sayılıyordu).
        # Paket kaybolursa onay gelmez, aynı paket yeniden gider; onay gelmişse paketin hepsi masaya ulaşmıştır.
        eksik, bitti, n = 0, 0, 0
        for kapsam, govde, uzun in _onayli_paketler(liste, grup):
            if _iptal():  # Live: yeni seçim geldi, kalan gitmez
                return bitti, "yeni seçim geldi, kesildi"
            sayac[0] += 1
            no = str(sayac[0])
            ack = f" Cmd('SendOSC '..(MZO or {int(osc_satir)})..' \\034/muzik/ack,s,{no}\\034')"
            tam = _lua(govde + ack) if govde is not None else None
            ok = False
            for deneme in range(4):
                if tam is not None and len(tam) <= 1800:
                    baglanti.komut(tam)
                else:  # çok uzun Lua satırı: kendisi ayrı, onayı ardından (eski yol)
                    for k in kapsam:
                        baglanti.komut(k)
                    baglanti.komut(_lua(ack.strip()))
                if log and deneme == 0:
                    for k in kapsam:
                        log(k)
                bitis = time.monotonic() + ((bekle if uzun else 2.0) * (1 + min(deneme, 1)))
                while time.monotonic() < bitis:
                    try:
                        p, _ = s.recvfrom(65535)
                        adres, args = osc_coz(p)
                    except Exception:
                        continue
                    if adres.endswith("/muzik/hata") and args:
                        h = str(args[0])
                        if h not in HATALAR and len(HATALAR) < 20:
                            HATALAR.append(h)
                            if log:
                                log("KONSOL REDDETTİ: " + h)
                        continue
                    if adres.endswith("/muzik/ack") and args and str(args[0]) == no:
                        ok = True
                        break
                if ok:
                    break
                n += 1
            if not ok:
                eksik += len(kapsam)
            bitti += len(kapsam)
            ILERLEME["n"] = bitti
            if _IPTAL[0] is None and (bitti // 12 != (bitti - len(kapsam)) // 12 or bitti == len(liste)):
                _ma3_cubuk(baglanti, "n", n=bitti)
            time.sleep(ara)
        ILERLEME["tekrar"] = n
        uy = f"{eksik} komutun onayı 4 denemede gelmedi, konsolda eksik olabilir" if eksik else ""
        if HATALAR:
            uy = (uy + " · " if uy else "") + "konsol şu komutu reddetti: " + HATALAR[0]
        return len(liste), uy
    finally:
        s.close()


def _onayli_paketler(liste, grup=12, sinir=1100):
    """Komutlar -> onaylı gönderim paketleri: (kapsadığı komutlar, Lua gövdesi, uzun sürebilir mi).
    Düz komutlar Cmd('...') olarak birleşir; Lua "..." komutları pcall içinde tek başına gider (hata verse de onay döner)."""
    out, cur = [], []

    def bosalt():
        if cur:
            out.append((list(cur), " ".join(_lua_cmd(k) for k in cur), False))
            cur.clear()
    for k in liste:
        if k.startswith('Lua "') and k.endswith('"') and '"' not in k[5:-1]:
            bosalt()
            ic = k[5:-1]
            if ic.startswith("Cmd('"):  # kare kare satırı (düz Cmd dizisi): konsolun reddettiği komut exe'ye geri bildirilir
                ic = _HATA_BAS + ic + _HATA_SON
            out.append(([k], "pcall(function() " + ic + " end)", "Import(" in ic or "Sounds" in ic))
            continue
        c = _lua_cmd(k)
        if cur and (len(cur) >= grup or sum(len(_lua_cmd(x)) + 1 for x in cur) + len(c) > sinir):
            bosalt()
        cur.append(k)
    bosalt()
    return out


# Kare kare satırlarında Cmd yerel olarak sarılır: Syntax / Illegal dönen ilk komut OSC /muzik/hata ile exe'ye gelir
# (sedat 5.12: bounce / içinden geçen konsolda simsiyah, ama neden belli değildi; pcall hatayı yutuyordu).
_HATA_BAS = ("local C0=Cmd local E='' local Cmd=function(x) local r=C0(x) local s=tostring(r):lower() "
             "if E=='' and (s:find('syntax') or s:find('illegal')) then E=x..' = '..tostring(r) end return r end ")
_HATA_SON = (" if E~='' then C0('SendOSC '..(MZO or 2)..' \\034/muzik/hata,s,'..(E:gsub('[,\\034]',' ')):sub(1,200)..'\\034') end")
HATALAR = []  # son gönderimde konsolun reddettiği komutlar


def _lua_cmd(k):
    """Tek komut -> Lua Cmd('...'). Çift tırnak \\034 olur (3 hane: ardından rakam gelse de bozulmaz) (dıştaki Lua "..." bozulmasın)."""
    return "Cmd('" + str(k).replace("\\", "\\\\").replace("'", "\\'").replace('"', "\\034") + "')"


def lua_paketle(liste, sinir=1200):
    """Komut listesi -> en çok ~sinir karakterlik Lua "..." komutları."""
    out, cur = [], []
    for k in secim_bol(list(liste)):
        if isinstance(k, str) and k.startswith('Lua "'):  # zaten Lua satırı (kare kare tablo): iç içe sarılmaz, kendi başına gider
            if cur:
                out.append(_lua(" ".join(cur)))
                cur = []
            out.append(k)
            continue
        c = _lua_cmd(k)
        if cur and sum(len(x) + 1 for x in cur) + len(c) > sinir:
            out.append(_lua(" ".join(cur)))
            cur = []
        cur.append(c)
    if cur:
        out.append(_lua(" ".join(cur)))
    return out


def _lua(kod):
    """MA3 'Lua' komutu: kod çift tırnak içinde gider, bu yüzden kodda yalnız tek tırnak kullanılır."""
    assert '"' not in kod
    return f'Lua "{kod}"'



def _bu_ip(hedef_ip):
    """Konsola giden yoldaki bu bilgisayarın IP'si (paket yollamaz)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((hedef_ip, 9))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def osc_hazirla_lua(ip, port):
    """MA3 In & Out > OSC: bu bilgisayara (ip:port) Send açık satırı bulur; yoksa ilk Send satırının IP'sini düzeltir,
    o da yoksa yeni satır açar. Satır numarası MZO (Lua global) olur: SendOSC'ler elle girilen numaraya değil ona gider.
    (Masada: 1. satır Send 127.0.0.1:8001, 2. satır Receive 8000 gma3; eski varsayılan 2 Receive satırıydı.)"""
    return _lua(
        "pcall(function() local o=ShowData().OSCBase "
        "local function G(x,a) local ok,v=pcall(function() return x:Get(a) end) if ok then return tostring(v) end return '' end "
        "local function A(v) v=v:lower() return v=='true' or v=='yes' or v=='1' or v=='on' end "
        "local function W(x,a,vs) for _,v in ipairs(vs) do pcall(function() x:Set(a,v) end) if G(x,a):lower()==tostring(v):lower() or (v==true and A(G(x,a))) then return end end end "
        f"local ip,pt='{ip}','{int(port)}' local bul,ilk=nil,nil "
        "for i,x in ipairs(o:Children()) do if A(G(x,'send')) and G(x,'port')==pt then "
        "if G(x,'destinationip')==ip then bul=i break end ilk=ilk or i end end "
        "if not bul and ilk then W(o:Children()[ilk],'destinationip',{ip}) bul=ilk end "
        "if not bul then local x=nil pcall(function() x=o:Append() end) if not x then pcall(function() x=o:Acquire() end) end "
        "if x then W(x,'destinationip',{ip}) W(x,'port',{tonumber(pt),pt}) W(x,'send',{true,'Yes','1'}) W(x,'sendcommand',{true,'Yes','1'}) W(x,'receive',{false,'No','0'}) "
        "pcall(function() o:Set('enableoutput','Yes') end) "
        "for i,y in ipairs(o:Children()) do if y==x then bul=i end end end end "
        # SendOSC, satırda 'Send Command' kapalıysa 'Illegal property' veriyor (masada görüldü, 4.12.2026; Send=Yes yetmiyor).
        # Genel 'Enable Output' da açılır. Satır bulununca her bağlantıda ikisi de açılır.
        "if bul then MZO=bul local y=o:Children()[bul] W(y,'sendcommand',{true,'Yes','1'}) pcall(function() o:Set('enableoutput','Yes') end) "
        "Printf('MuzikAnaliz: OSC geri satiri '..bul..' -> '..ip..':'..pt..' (send command '..G(y,'sendcommand')..', enable output '..G(o,'enableoutput')..')') end end)")


def osc_hazirla(baglanti, dinle_port):
    """Uzak konsolda geri OSC satırını kur (aynı bilgisayardaki onPC dosyadan okunur, gerekmez)."""
    if not _yerel_mi(baglanti):
        baglanti.komut(osc_hazirla_lua(_bu_ip(baglanti.hedef[0]), dinle_port))
        time.sleep(0.15)


def _yerel_mi(baglanti):
    return baglanti.hedef[0] in ("127.0.0.1", "localhost", "::1") or baglanti.hedef[0] in _yerel_ipler()


# MA3'ün tüm ekranlarında (1-10; letterbox'ta tek satır) yanıp sönen kırmızı uyarı kutusu (ScreenOverlay/FullScreen katmanına UIObject; TEXTER/KutuYazi yöntemi).
# Kod Lua global fonksiyonları olarak birkaç parça halinde kurulur (tek Lua komutu çok uzun olmasın),
# sonra MZK.gt (gönderim) / MZK.lt (LIVE) metinleri verilip MZKgoster() çağrılır. Timer 1.5 sn'de bir
# rengi parlak/koyu değiştirir; MA bir menüyle kutuyu silerse aynı tikte yeniden çizer. İkisi de boşsa kutu ve renk grubu silinir.
_MZK_KUR = [
    "MZK=MZK or {} MZK.TAG='MZKUYARI' MZK.B=MZK.B or {} "
    "function MZKn(v) if type(v)=='number' then return v end return tonumber((string.gsub(tostring(v or ''),'[()]',''))) or 0 end "
    "function MZKdisp(i) local okh,ht=pcall(HostType) local onpc=okh and tostring(ht):lower():find('onpc')~=nil "
    "if not onpc and GetDisplayByIndex then local ok,d=pcall(GetDisplayByIndex,i) if ok then return d end end "
    "local ok,d=pcall(function() return Root().GraphicsRoot.PultCollect:Ptr(1).DisplayCollect:Ptr(i) end) if ok then return d end end "
    "function MZKekr() local r,g={},{} for i=1,10 do local d=MZKdisp(i) if d and not g[d] then g[d]=true table.insert(r,d) end end return r end "
    "function MZKlayer(d) local first for _,ln in ipairs({'FullScreen','ScreenOverlay'}) do local ok,l=pcall(function() return d[ln] end) "
    "if ok and l then first=first or l if MZKn(l.W)>100 and MZKn(l.H)>40 then return l end end end return first end "
    "function MZKh(x) local s='0123456789ABCDEF' local a=math.floor(x/16) local b=x-16*a return s:sub(a+1,a+1)..s:sub(b+1,b+1) end",

    "function MZKc(r,g,b) local nm='C'..MZKh(r)..MZKh(g)..MZKh(b) MZK.cc=MZK.cc or {} local c=MZK.cc[nm] "
    "if c and IsObjectValid(c) then return c end c=nil pcall(function() local gs=Root().ColorTheme.ColorGroups local grp=nil "
    "for i=1,gs:Count() do if gs[i] and gs[i].Name==MZK.TAG then grp=gs[i] end end "
    "if not grp then grp=gs:Append('ColorGroup') grp.Name=MZK.TAG end "
    "for i=1,grp:Count() do if grp[i] and grp[i].Name==nm then c=grp[i] end end "
    "if not c then c=grp:Append('Color') c.Name=nm end c.RGBA=MZKh(r)..MZKh(g)..MZKh(b)..'FF' end) MZK.cc[nm]=c return c end "
    "function MZKsil() for _,d in ipairs(MZKekr()) do for _,ln in ipairs({'FullScreen','ScreenOverlay','ModalOverlay'}) do "
    "local ok,l=pcall(function() return d[ln] end) if ok and l then for i=l:Count(),1,-1 do local ch=l[i] "
    "local n=ch and tostring(ch.Name or '') or '' if n:sub(1,#MZK.TAG)==MZK.TAG then "
    "if not pcall(function() Obj.Delete(l,i) end) then if not pcall(function() l:Remove(i) end) then pcall(function() ch.Visible='No' end) end end "
    "end end end end end MZK.B={} end",

    "function MZKlbl(p,w,y,h,t,f,c) local o=p:Append('UIObject') o.X=0 o.Y=y o.W=w o.H=h o.HasHover='No' "
    "pcall(function() o.BackColor=Root().ColorTheme.ColorGroups.Global.Transparent end) o.Text=t o.Font=f o.TextalignmentH='Centre' "
    "pcall(function() o.Textshadow=1 end) local cc=MZKc(c[1],c[2],c[3]) if cc then pcall(function() o.TextColor=cc end) end return o end "
    "function MZKrenk() local c=MZK.yan and MZKc(225,0,0) or MZKc(105,0,0) if not c then return end "
    "for _,k in ipairs(MZK.B) do if IsObjectValid(k.bg) then pcall(function() k.bg.BackColor=c end) end end end "
    "function MZKyaz(k) if k.ince then k.l[1].Text=(MZK.t1 or '')..'  -  '..(MZK.t2 or '')..'   '..(MZK.t3 or '') "
    "else k.l[1].Text=MZK.t1 or '' k.l[2].Text=MZK.t2 or '' k.l[3].Text=MZK.t3 or '' end end",

    "function MZKciz1(d) local l=MZKlayer(d) if not l then return end "
    "local W,H=MZKn(d.W),MZKn(d.H) local lw,lh=MZKn(l.W),MZKn(l.H) if lw>100 and (W<100 or lw<W) then W=lw end if lh>40 and (H<40 or lh<H) then H=lh end "
    "if W<100 or H<40 then return end local ince=H<220 local bw=math.min(640,W-40) local bh=170 if ince then bw=W-20 bh=math.min(60,H-10) end "
    "local b=l:Append('UIObject') b.Name=MZK.TAG b.X=math.floor((W-bw)/2) b.Y=math.floor((H-bh)/2) b.W=bw b.H=bh b.HasHover='No' "
    "pcall(function() b.ClipChildren='Yes' end) local k={bg=b,ince=ince,l={}} "
    "if ince then k.l[1]=MZKlbl(b,bw,0,bh,'','Regular32',{255,255,255}) else "
    "k.l[1]=MZKlbl(b,bw,16,52,'','Regular32',{255,255,255}) k.l[2]=MZKlbl(b,bw,72,38,'','Medium20',{255,255,255}) "
    "k.l[3]=MZKlbl(b,bw,116,38,'','Medium20',{255,215,215}) end MZKyaz(k) table.insert(MZK.B,k) end "
    "function MZKciz() MZKsil() MZK.yan=true for _,d in ipairs(MZKekr()) do pcall(MZKciz1,d) end MZKrenk() end "
    "function MZKsag() if #MZK.B==0 then return false end for _,k in ipairs(MZK.B) do if not IsObjectValid(k.bg) then return false end "
    "for _,o in ipairs(k.l) do if not IsObjectValid(o) then return false end end end return true end",

    "function MZKkapat() MZK.gt=nil MZK.lt=nil MZKsil() MZK.cc={} pcall(function() local gs=Root().ColorTheme.ColorGroups "
    "for i=gs:Count(),1,-1 do if gs[i] and gs[i].Name==MZK.TAG then if not pcall(function() Obj.Delete(gs,i) end) then pcall(function() gs:Remove(i) end) end end end end) end "
    "function MZKsaat() local ok,v=pcall(os.time) if ok and v then return v end return 0 end "
    "function MZKtik() if not (MZK.gt or MZK.lt) then return end MZK.yan=not MZK.yan "
    # gönderim 30 sn ilerlemezse (exe kapandı / ağ koptu) kutu bunu söyler, sonsuza dek 'gönderiliyor' demez
    "if MZK.gt and MZK.zt and MZK.zt>0 and MZKsaat()-MZK.zt>30 and MZK.gt[1]~='GONDERIM YARIDA KALDI' then "
    "MZK.gt={'GONDERIM YARIDA KALDI','Exe baglantisi koptu - tekrar gonderin',MZK.gt[3]} MZKgoster() return end "
    "if not MZKsag() then MZKciz() else MZKrenk() end end "
    "function MZKgoster() local t=MZK.gt or MZK.lt if not t then MZKkapat() return end MZK.t1,MZK.t2,MZK.t3=t[1],t[2],t[3] "
    "if MZK.gt and MZK.gt[1]~='GONDERIM YARIDA KALDI' then MZK.zt=MZKsaat() end "
    "if MZKsag() then for _,k in ipairs(MZK.B) do MZKyaz(k) end else MZKciz() end "
    # Timer erken durdurulamıyor (MA3 Lua): 500000 tur yerine 8'er tur (12 sn); kutu açıksa bitince yeniden kurulur, kapanınca durur.
    # Eskiden kutu kapansa da günlerce her 1.5 sn'de çalışıyordu: MA3'te Lua göstergesi sürekli yanıp sönüyordu.
    "MZKkur() end "
    "function MZKbitti() MZK.tm=nil if MZK.gt or MZK.lt then MZKkur() end end "
    "function MZKkur() if MZK.tm then return end MZK.tm=true if not pcall(function() Timer(MZKtik,1.5,8,MZKbitti) end) then MZK.tm=nil end end",
]


def _mzk_kur(baglanti):
    for k in _MZK_KUR:
        baglanti.komut(_lua(k))
        time.sleep(0.03)


def _mzk(baglanti, kod):
    baglanti.komut(_lua("pcall(function() " + kod + " end)"))


def _ma3_cubuk(baglanti, ne, top=0, n=0):
    """MA3 ekranında yanıp sönen kutu: 'MUZIKANALIZ GONDERIYOR / Lutfen konsola dokunmayin / n / top'."""
    if ne == "ac":
        _mzk_kur(baglanti)
        _mzk(baglanti, f"MZK.gn={int(top)} MZK.gt={{'DATA GONDERILIYOR','Lutfen konsola dokunmayin','0 / {int(top)}'}} MZKgoster()")
    elif ne == "n":
        _mzk(baglanti, f"if MZK.gt then MZK.gt[3]='{int(n)} / '..(MZK.gn or '?') MZKgoster() end")
    else:
        _mzk(baglanti, "MZK.gt=nil MZKgoster()")
        baglanti.komut(_lua("Printf('Data gonderimi bitti')"))


def ma3_bagli_uyari(baglanti, ac, ad=""):
    """LIVE açıkken MA3 ekranında yanıp sönen kutu: '<AD> BAGLI / Konsola dokunmayin'. LIVE kapanınca kalkar."""
    import re as _re
    ad = _re.sub(r"[^A-Za-z0-9 _.-]", "", str(ad or ""))[:24].upper() or "KULLANICI"
    if ac:
        _mzk_kur(baglanti)
        _mzk(baglanti, f"MZK.lt={{'{ad} BAGLI','Konsola dokunmayin','LIVE - konsola anlik data gidiyor'}} MZKgoster()")
        baglanti.komut(_lua(f"Printf('{ad} bagli (LIVE), konsola dokunmayin')"))
    else:
        _mzk(baglanti, "MZK.lt=nil MZKgoster()")
        baglanti.komut(_lua("Printf('LIVE kapandi')"))


def baglanti_testi(baglanti, dinle_port=8001, osc_satir=2, sure=3.0):
    """Bağlantı testi (sequence / timecode yazmadan): konsoldan cevap istenir (uzakta SendOSC, aynı bilgisayarda
    %TEMP% dosyası), sonra MA3 ekranının ortasında 'MuzikAnaliz bağlantısı tamam' kutusu açılır.
    Dönüş: (cevap geldi mi, not)"""
    import os
    yerel = baglanti.hedef[0] in ("127.0.0.1", "localhost", "::1") or baglanti.hedef[0] in _yerel_ipler()
    jeton = str(int(time.time() * 1000) % 1000000)
    dosya = os.path.join(os.environ.get("TEMP") or os.environ.get("TMP") or ".", "muzik_test.txt")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    dinliyor = True
    try:
        s.bind(("0.0.0.0", int(dinle_port)))
    except OSError:
        dinliyor = False
    s.settimeout(0.25)
    if yerel:
        baglanti.komut(_lua(f"pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_test.txt','w') f:write('{jeton}') f:close() end)"))
    else:
        osc_hazirla(baglanti, dinle_port)
        baglanti.komut(_lua(f"Cmd('SendOSC '..(MZO or {int(osc_satir)})..' \\034/muzik/ack,s,t{jeton}\\034')"))
    geldi, bitis = False, time.monotonic() + sure
    try:
        while time.monotonic() < bitis and not geldi:
            if yerel:
                try:
                    with open(dosya, encoding="utf-8") as f:
                        geldi = f.read().strip() == jeton
                except OSError:
                    pass
                time.sleep(0.2)
                continue
            if not dinliyor:
                break
            try:
                p, _ = s.recvfrom(65535)
                adres, args = osc_coz(p)
                geldi = adres.endswith("/muzik/ack") and bool(args) and str(args[0]) == "t" + jeton
            except Exception:
                continue
    finally:
        s.close()
    # ekranda kutu (MessageBox konsolu kullanıcı basana kadar bekletebilir: cevap ondan önce istendi)
    baglanti.komut(_lua("local m='MuzikAnaliz baglantisi tamam' Printf(m) "
                        "pcall(function() MessageBox({title='MuzikAnaliz',message=m,commands={{value=1,name='Tamam'}},timeout=6000}) end)"))
    if geldi:
        return True, "masa cevap verdi"
    if yerel:
        return False, "masadan cevap gelmedi: onPC açık mı, In & Out > OSC'de 8000 Receive Command satırı var mı"
    return False, ("komut gitti ama cevap gelmedi: MA3 In & Out > OSC'de bu bilgisayarın IP'sine 8001 Send + Send Command açık satır yok mu, Enable Output kapalı mı?"
                   if dinliyor else f"{dinle_port} portu dinlenemedi")


def test_komutlari(seq=999, tc=999):
    """Üç adım: (1) OSC + Lua çalışıyor mu, (2) sequence / cue kurulabiliyor mu, (3) timecode + marker uzaktan kurulabiliyor mu."""
    return [
        _lua("Printf('MuzikAnaliz test 1: OSC ve Lua tamam')"),
        f"Delete Sequence {seq} /nc",  # her testte temiz baştan (eski test sequence'ı birikmesin)
        f"Store Sequence {seq} Cue 1 Thru 2 /m /nc",
        f'Label Sequence {seq} "MUZIK TEST"',
        f'Label Sequence {seq} Cue 1 "Intro"',
        f'Label Sequence {seq} Cue 2 "Drop"',
        _lua(f"local s=DataPool().Sequences[{seq}] Printf('MuzikAnaliz test 2 (sequence): '..(s and 'tamam' or 'kurulamadi'))"),
        _lua("local ok,e=pcall(function() "
             f"Cmd('Delete Timecode {tc} /nc') Cmd('Store Timecode {tc} /nc') "
             f"local t=DataPool().Timecodes[{tc}] t:Set('Name','MUZIK TEST TC') t:Set('Duration','60') "
             "local g=t:Append('TrackGroup') g:Set('Name','Test') "
             "local mt=g:Append('MarkerTrack') local m=mt:Append('Marker') "
             "m:Set('Name','Drop') m:Set('Duration','8') m:Set('RawStart',10*16777216) "
             f"local tr=g:Append('Track') tr:Set('Target',DataPool().Sequences[{seq}]) "
             "local ev=tr:Append('TimeRange'):Append('CmdSubTrack'):Append('CmdEvent') ev:Set('Time','10') ev:Set('Token','Go+') "
             "end) Printf('MuzikAnaliz test 3 (timecode + marker + olay): '..(ok and 'tamam' or tostring(e)))"),
        _lua(f"local ok,e=pcall(function() local t=DataPool().Timecodes[{tc}] local m=nil for _,x in ipairs(t:Children()[1]:Children()) do if x:GetClass()=='MarkerTrack' then m=x:Children()[1] end end local a={{}} "
             "for i=0,m:PropertyCount()-1 do local n=m:PropertyName(i) a[#a+1]=n..'='..tostring(m:Get(n)) end "
             "Printf('MuzikAnaliz test 4 (marker ozellikleri): '..table.concat(a,' ')) end) if not ok then Printf('MuzikAnaliz test 4: '..tostring(e)) end"),
    ]


def sarki_komutlari(outdir):
    """Seçili şarkının sequence / cue yapısı (USB'deki makroyla aynı satırlar, timecode içe alma hariç)."""
    import os
    import ma3
    import serit
    data = serit.yukle(os.path.join(outdir, "seritler.json"))
    spec = serit.ma3_spec(data)
    return [k for k in ma3.macro_lines(spec, []) if k != "ClearAll"], spec


# ---------------- Canlı timecode: düzenleyicide değişen şeritleri konsoldaki timecode'a yazar ----------------
# Konsoldaki timecode daha önce plugin ile kurulmuş olmalı (track adları = şerit adları). Her şerit için:
# track adıyla bulunur, olayları silinir, yenileri eklenir. Goto olayları track'in kendi sequence'ındaki cue'ya bağlanır.
# Yeni eklenen şeritte konsolda sequence yoksa kurulur, track yoksa timecode'un ilk grubuna açılır.

_TC_YARDIM = (
    "local function P(m) Printf('MuzikAnaliz canli: '..m) end local function K(o) "  # pcall nil / sayı gibi değerlerde de {} döndürür
    "local ok,r=pcall(function() return o:Children() end) if ok and type(r)=='table' then return r end return {} end "
    "local function TB(no,ad) local tc=DataPool().Timecodes[no] if not tc then return nil,'tc '..no..' yok' end "
    "for _,g in ipairs(K(tc)) do for _,t in ipairs(K(g)) do "
    "if (t.name or t.Name)==ad then return t end end end return nil,ad..' yok' end "
    "local function SUB(t) local r=K(t)[1] if not r then r=t:Append('TimeRange') r=K(t)[1] or r end if not r then return nil end "
    "local s=K(r)[1] if not s then s=r:Append('CmdSubTrack') s=K(r)[1] or s end return s end "
)
_TC_TBK = (
    "local function TBK(no,ad,sq) local t,h=TB(no,ad) if t then return t,false end "
    "local tc=DataPool().Timecodes[no] if not tc then Cmd('Store Timecode '..no..' /nc') tc=DataPool().Timecodes[no] "
    "if tc then P('timecode '..no..' kuruldu') else return nil,h end end "
    # timecode kurulunca MA3'ün açtığı boş 'Track 1' (hedefsiz, içinde TimeRange olsa da olaysız) ilk şerit için kullanılır, boş kalmaz
    "local function E(x) if x.target then return end for _,r in ipairs(K(x)) do for _,u in ipairs(K(r)) do if #K(u)>0 then return end end end return 1 end "
    "local g=K(tc)[1] or tc:Append('TrackGroup') for _,x in ipairs(K(g)) do if E(x) and tostring(x.name):find('^Track') then t=x break end end "
    "t=t or g:Append('Track') t:Set('Name',ad) "
    "if sq then t:Set('Target',sq) end return t,true end "
)


_K_TANIM = ("local function K(o) local ok,r=pcall(function() return o:Children() end) "
            "if ok and type(r)=='table' then return r end return {} end ")
# sequence numarayla değil ADIYLA bulunur: şerit silinip eklense, numaralar kaysa da track hep kendi sequence'ine bağlanır
_QA = "local function QA(a) for _,x in ipairs(K(DataPool().Sequences)) do if tostring(x.name)==a then return x end end end "


def _lua_dizi(ad, nolar):
    """Cue numaraları -> kısa Lua: ardışık tam sayılar aralık olur (389 cue = 'R(1,389)'). Eskiden {1,2,...,389} tek satırda
    MA3'ün satır sınırını (~1830 karakter) aşıp kesiliyor, KICK gibi çok cue'lu sequence hiç kurulmuyordu."""
    nolar = [_cue_no(c) for c in nolar]
    parca, i = [], 0
    while i < len(nolar):
        a = nolar[i]
        j = i
        while isinstance(a, int) and j + 1 < len(nolar) and nolar[j + 1] == nolar[j] + 1 and isinstance(nolar[j + 1], int):
            j += 1
        parca.append(f"R({a},{nolar[j]})" if j > i else f"R({a},{a})" if isinstance(a, int) else f"{ad}[#{ad}+1]={a}")
        i = j + 1
    return f"local {ad}={{}} local function R(a,b) for k=a,b do {ad}[#{ad}+1]=k end end " + " ".join(parca) + " "


def _seq_kur(no, ad, cues, restart=None, sil=()):
    """Sequence konsolda adıyla aranır. Varsa ona dokunulmaz (yalnız exe'de yeni eklenen cue'lar açılır). Yoksa
    şeridin numarasına kurulur; o numara başka bir sequence'le doluysa ilk boş numaraya. Cue'lar programmer'dan /m ile oluşur."""
    n = max(1, len(cues))
    a = _ad_temiz(ad)
    return _lua(
        _K_TANIM + _QA + _lua_dizi("C", cues or [1]) + (_lua_dizi("D", sil).replace("function R(", "function RD(").replace(" R(", " RD(") if sil else "")
        + "local KP={} " + " ".join(f"KP[{_cue_no(c)}]={_cue_no(c['kopya'])}" for c in cues or [] if isinstance(c, dict) and c.get("kopya")) + " "
        + f"local a='{a}' local q=QA(a) "
        f"if not q then local n={int(no)} while DataPool().Sequences[n] do n=n+1 end "
        f"if n~={int(no)} then Printf('MuzikAnaliz canli: sequence {int(no)} dolu, '..a..' '..n..' numaraya kuruluyor') end "
        "for _,k in ipairs(C) do Cmd('Store Sequence '..n..' Cue '..k..' /m /nc') end "
        "Cmd('Label Sequence '..n..' \\034'..a..'\\034') "
        "Cmd('Set Sequence '..n..' Property \\034WrapAround\\034 \\034Yes\\034') "
        + ("Cmd('Set Sequence '..n..' Property \\034RestartMode\\034 \\034Next Cue\\034') " if restart == "next" else "") +
        f"Printf('MuzikAnaliz canli: yeni sequence '..n..' '..a..' kuruldu ({n} cue)') "
        # sequence vardı: exe'de eklenen yeni cue'lar konsolda yoksa açılır (timecode 'cue yok' demesin)
        "else local var={} for _,x in ipairs(K(q)) do local k=tonumber(x.no) if k then var[k]=true var[k/1000]=true end end local yeni={} "
        "for _,k in ipairs(C) do if not var[k] then "
        "if KP[k] and var[KP[k]] then Cmd('Copy '..q:ToAddr()..' Cue '..KP[k]..' At '..q:ToAddr()..' Cue '..k..' /nc') "
        "else Cmd('Store '..q:ToAddr()..' Cue '..k..' /m /nc') end yeni[#yeni+1]=k end end "
        "if #yeni>0 then Printf('MuzikAnaliz canli: '..a..' yeni cue: '..#yeni) end "
        # exe'de silinen cue'lar konsolda da silinir (yoksa sessizce geçilir)
        + ("for _,k in ipairs(D) do if var[k] then Cmd('Delete '..q:ToAddr()..' Cue '..k..' /nc') Printf('MuzikAnaliz canli: '..a..' cue '..k..' silindi') end end " if sil else "")
        + "end")


def _seq_yedek(ad, cues, izin=None):
    """Yapı değişti mi (konsoldaki sequence'te exe'de olmayan cue'lar var): önce sequence'in YEDEĞİ boş bir numaraya
    kopyalanır, sonra fazla cue'lar silinir (Go+ eski cue'lara gitmesin). Yedek, kullanıcı silene kadar pool'da kalır.
    izin: yalnız bu cue'lar silinebilir (exe'nin daha önce gönderdiği, artık olmayanlar); konsolda elle eklenenlere dokunulmaz.
    Ayrı Lua satırı: _seq_kur ile birlikte MA3'ün satır sınırını aşmasın."""
    a = _ad_temiz(ad)
    iz = ""
    if izin is not None:
        iz = _lua_dizi("Z", izin).replace("function R(", "function RZ(").replace(" R(", " RZ(") + "local izn={} for _,k in ipairs(Z) do izn[k]=true end "
    kosul = " and (izn[k] or izn[k/1000])" if izin is not None else ""
    return _lua(
        _K_TANIM + _QA + _lua_dizi("C", cues or [1]) + iz + f"local a='{a}' local q=QA(a) if not q then return end "
        "local ist={} for _,k in ipairs(C) do ist[k]=true end local fz={} "
        f"for _,x in ipairs(K(q)) do local k=tonumber(x.no) if k and k>0 and not ist[k] and not ist[k/1000]{kosul} then fz[#fz+1]=(k>=1000 and k%1000==0) and k/1000 or k end end "
        "if #fz>0 then local y=q.no+1 while DataPool().Sequences[y] do y=y+1 end "
        "local tr='' pcall(function() tr=os.date('%d.%m %H:%M') end) "
        "Cmd('Copy '..q:ToAddr()..' At Sequence '..y..' /nc') Cmd('Label Sequence '..y..' \\034'..a..' YEDEK '..tr..'\\034') "
        "for _,k in ipairs(fz) do Cmd('Delete '..q:ToAddr()..' Cue '..k..' /nc') end "
        "Printf('MuzikAnaliz canli: '..a..' yapisi degisti: yedek sequence '..y..', '..#fz..' eski cue silindi') end ")


def _seq_cmd(ad, parcalar, n=20):
    """Adıyla bulunan sequence üzerinde komutlar: parcalar = [(komut_bas, komut_son)] -> Cmd(bas..adres..son)."""
    out = []
    for i in range(0, len(parcalar), n):
        cm = " ".join(f"Cmd('{b_}'..A..'{s_}')" for b_, s_ in parcalar[i:i + n])
        out.append(_lua(_K_TANIM + _QA + f"local q=QA('{_ad_temiz(ad)}') if q then local A=q:ToAddr() {cm} end"))
    return out


def _cue_no(c):
    v = c.get("no", 1) if isinstance(c, dict) else c
    try:
        f = float(v)
        return int(f) if f == int(f) else f
    except (TypeError, ValueError):
        return 1


def _bolum_app_kur(spec, out):
    """Bölüm renklerinin Appearance'ları: sabit sıra (intro, groove, verse, nakarat, breakdown, build-up, drop, outro aynı renkse
    aynı numara), her gönderimde yeniden yazılır. Önceden yalnız ANA giderken kuruluyordu; ANA gitmeyince marker'lar
    boş Appearance'a bağlanıp renksiz kalıyordu."""
    try:
        from serit import BOLUM_RENK
    except Exception:
        BOLUM_RENK = {}
    adlar = {}
    for ad, hx in BOLUM_RENK.items():
        adlar.setdefault(hx.lower(), ad)
    for b in spec.get("bolumler") or []:
        hx = (b.get("renk") or "").lower()
        if len(hx) == 7:
            adlar.setdefault(hx, (b.get("ad") or "").split(" ")[0])
    for s in spec.get("sequenceler") or []:
        for c in s.get("cues", []):
            hx = (c.get("renk") or "").lower()
            if len(hx) == 7:
                adlar.setdefault(hx, str(c.get("bolum") or ""))
    bolum_app = {}
    for k, (hx, ad) in enumerate(adlar.items(), 1):
        an = _APP['bolum'] + k
        r, g, b = (int(hx[j:j + 2], 16) for j in (1, 3, 5))
        bolum_app[hx] = bolum_app[hx.upper()] = an
        out += [f'Store Appearance {an} "Bolum {_ad_temiz(ad)}" /o /nc',
                f'Set Appearance {an} Property "Name" "Bolum {_ad_temiz(ad)}"',
                f'Set Appearance {an} Property "BackR" {r}', f'Set Appearance {an} Property "BackG" {g}',
                f'Set Appearance {an} Property "BackB" {b}', f'Set Appearance {an} Property "BackAlpha" 255',
                f'Set Appearance {an} Property "Color" "{r / 255:.3f},{g / 255:.3f},{b / 255:.3f},1"']
    return bolum_app


def _renk_komutlari(s, an, bolum_app):
    """Şerit rengi (PDF / Reaper ile aynı) sequence'a, ANA cue'larına bölüm rengi."""
    def gor(no, hx, ad):
        r, g, b = (int(hx[k:k + 2], 16) for k in (1, 3, 5))
        return [f'Store Appearance {no} "{_ad_temiz(ad)}" /o /nc',
                # her özellik ayrı Set: tek satırda birden fazla özellik konsolda tutmayabiliyor
                f'Set Appearance {no} Property "BackR" {r}', f'Set Appearance {no} Property "BackG" {g}',
                f'Set Appearance {no} Property "BackB" {b}', f'Set Appearance {no} Property "BackAlpha" 255',
                f'Set Appearance {no} Property "Color" "{r / 255:.3f},{g / 255:.3f},{b / 255:.3f},1"']
    out, atama = [], []
    if len(s.get("renk") or "") == 7:
        out += gor(an, s["renk"], s["ad"])
        atama.append((f"Assign Appearance {an} At ", ""))
    for c in s.get("cues", []):
        hx = c.get("renk") or ""
        if len(hx) != 7:
            continue
        if hx not in bolum_app:
            bolum_app[hx] = max(bolum_app.values(), default=_APP['bolum']) + 1
            out += gor(bolum_app[hx], hx, "Bolum " + str(c.get("bolum") or ""))
        atama.append((f"Assign Appearance {bolum_app[hx]} At ", f" Cue {c['no']}"))
    return out + (_seq_cmd(s["ad"], atama) if atama else [])


def _tc_sil(tc, ad, n_ev, seq_ad="", app=0):
    """İki satır (MA3 uzun Lua satırını kesiyor): 1) track'i bul / kur, hedefini adıyla bulunan sequence yap 2) eski olayları sil."""
    yard = _TC_YARDIM.split(" local function SUB")[0] + " "
    return [_lua(
        "local ok,e=pcall(function() " + yard + _TC_TBK + _QA +
        f"local A='{ad}' local q=QA('{_ad_temiz(seq_ad)}') local t,h=TBK({tc},A,q) if not t then P(h) return end "
        "if h then P(A..': yeni track') elseif q and tostring(t.target and t.target:ToAddr())~=q:ToAddr() then t:Set('Target',q) P(A..': hedef sequence duzeltildi') end "
        "if not q then P(A..': sequence bulunamadi') end "
        + (f"Cmd('Assign Appearance {int(app)} At '..t:ToAddr()) " if app else "") +
        "end) if not ok then Printf('MuzikAnaliz canli hata: '..tostring(e)) end"),
        _lua("local ok,e=pcall(function() " + _TC_YARDIM +
             f"local A='{ad}' local t=TB({tc},A) if not t then return end "
             f"local s=SUB(t) if not s then P(A..': olay yazilamadi') return end local c=K(s) for i=#c,1,-1 do Cmd('Delete '..c[i]:ToAddr()..' /nc') end "
             f"P(A..': {n_ev} olay geliyor') "
             "end) if not ok then Printf('MuzikAnaliz canli hata: '..tostring(e)) end")]


def _tc_ekle(tc, ad, olaylar):
    ev = ",".join("{%.3f,'%s',%s}" % (e[0], e[1], _cue_no(e[2])) for e in olaylar)  # cue no ondalık olabilir (1.5)
    return _lua(
        "local ok,e=pcall(function() " + _TC_YARDIM +
        f"local t=TB({tc},'{ad}') if not t then return end local s=SUB(t) if not s then return end local q=t.target "
        ""
        "local function CB(no) for _,c in ipairs(K(q)) do "
        "local n=tonumber(c.no) if n==no or n==math.floor(no*1000+0.5) then return c end end end "
        f"for _,x in ipairs({{{ev}}}) do local v=s:Append('CmdEvent') v:Set('Time',string.format('%.3f',x[1])) "
        "v:Set('Token',x[2]) if x[2]=='Goto' then local c=CB(x[3]) if c then v:Set('CueDestination',c) end end end "
        "end) if not ok then Printf('MuzikAnaliz canli hata: '..tostring(e)) end")


def _tc_duzelt(tc, ad, n_ev, degis):
    """Update'te yalnız yeri / cue'su değişen olaylar: track'teki olay sayısı son gönderimle aynıysa sıradaki olay yerinde
    düzeltilir (bütün satır silinip yeniden yazılmaz). Sayı tutmazsa (konsolda elle değişmiş) dokunmaz, uyarı verir."""
    ev = ",".join("{%d,%.3f,'%s',%s}" % (i + 1, e[0], e[1], _cue_no(e[2])) for i, e in degis)
    return _lua(
        "local ok,e=pcall(function() local function K(o) local ok,r=pcall(function() return o:Children() end) "
        "if ok and type(r)=='table' then return r end return {} end local function P(m) Printf('MuzikAnaliz canli: '..m) end "
        f"local A='{ad}' local t for _,g in ipairs(K(DataPool().Timecodes[{tc}])) do for _,x in ipairs(K(g)) do "
        "if (x.name or x.Name)==A then t=x end end end if not t then P(A..': track yok, tam gonder') return end "
        f"local c=K(K(K(t)[1])[1]) if #c~={n_ev} then P(A..': olay sayisi '..#c..', beklenen {n_ev}: tam gonder') return end "
        "local q=t.target local function CB(no) for _,x in ipairs(K(q)) do "
        "local n=tonumber(x.no) if n==no or n==math.floor(no*1000+0.5) then return x end end end "
        f"local L={{{ev}}} local H={{}} for j,x in ipairs(L) do H[j]=c[x[1]] end "  # önce tutamaçlar: Time değişince sıra kayabilir
        "for j,x in ipairs(L) do local v=H[j] v:Set('Time',string.format('%.3f',x[2])) v:Set('Token',x[3]) "
        "if x[3]=='Goto' then local d=CB(x[4]) if d then v:Set('CueDestination',d) end end end "
        "P(A..': '..#L..' olay duzeltildi') "
        "end) if not ok then Printf('MuzikAnaliz canli hata: '..tostring(e)) end")


def _ad_temiz(s):
    return "".join(ch for ch in str(s) if ch not in "'\"\\")[:40]


def ma3_kutuphane():
    """Bu bilgisayardaki grandMA3 onPC kütüphanesi (ses dosyası buradan konsola alınır)."""
    import os
    adaylar = [os.environ.get("GMA3_LIBRARY") or "",
               os.path.join(os.environ.get("PROGRAMDATA") or r"C:\ProgramData", "MALightingTechnology", "gma3_library"),
               os.path.expanduser("~/MALightingTechnology/gma3_library")]
    return next((a for a in adaylar if a and os.path.isdir(a)), None)


SES_GECICI_TC = 9990  # ses bu boş timecode'a içe alınır, Sounds havuzuna girince silinir


def ses_komutlari(outdir, tc, data, spec, uzak=False, ses_var=None):
    """Müziği konsoldaki timecode'a ekler: ses track'li küçük timecode XML'i MA3 kütüphanesine yazılır,
    konsol onu geçici bir timecode'a içe alır (ses Sounds havuzuna girer), sonra asıl timecode'a o sese bakan
    bir track açılır ve geçici timecode silinir. Track zaten varsa hiçbir şey yapılmaz.
    Dönüş: (komutlar, not)"""
    import os
    import ma3
    yol = data.get("mp3") or ""
    if not os.path.isfile(yol):
        return [], "müzik dosyası yok"
    try:  # mp4'ten analiz edilenlerde müzik wav: konsola mp3 olarak gider (büyük wav Sounds havuzuna girmiyordu)
        import ses
        yol = ses.konsol_mp3(yol)
    except Exception as e:
        return [], f"müzik mp3'e çevrilemedi: {e}"
    if os.path.splitext(yol)[1].lower() not in (".mp3", ".wav", ".ogg"):
        return [], "müzik mp3 / wav değil"
    if os.path.getsize(yol) > 95 * 2**20:
        return [], "müzik 95 MB'tan büyük (MA3 Sounds havuzu sınırı 100 MB)"
    if uzak:  # konsol başka bilgisayarda: buradaki kütüphane yolu orada yok (Import boşa gidiyordu). Ses konsolun
        # Sounds havuzunda zaten varsa (aynı adla) timecode'a bağlanır, yoksa not düşülür.
        return _ses_uzak(tc, spec, yol, outdir, ses_var)
    kut = ma3_kutuphane()
    if not kut:
        return [], "müzik eklenemedi: bu bilgisayarda grandMA3 onPC kütüphanesi yok (konsol başka cihazdaysa Dosyaları üret ile)"
    d = os.path.join(kut, "datapools", "timecodes")
    os.makedirs(d, exist_ok=True)
    # ses4: kısa ASCII ad (uzun / Türkçe harfli adda konsol kütüphanede bulamıyordu), boyutu sınırlı mp3
    dosya = "ma_ses4_" + "".join(c if (c.isascii() and c.isalnum()) else "_" for c in os.path.basename(outdir).translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")))[:40]
    fp = os.path.join(d, dosya + ".xml")
    if not os.path.isfile(fp) or os.path.getmtime(fp) < os.path.getmtime(yol):
        ma3.ses_tc_xml(yol, float(data.get("sure") or 0), fp)
    mb = os.path.getsize(fp) / 2**20
    # onPC kütüphane listesini yalnız açılışta okuyor: sonradan yazılan XML 'Import Library'de bulunamıyordu (Object not found).
    # Dosya yoluyla doğrudan geçici timecode'a alınır (konsolda denendi: Timecodes[n]:Import(klasör, dosya) -> true, ses Sounds'a girdi)
    kdir = d.replace("\\", "/").replace("'", "").rstrip("/") + "/"
    ad = ma3.ses_ad(yol)
    tad = ma3.muzik_track_ad(yol)
    g = SES_GECICI_TC
    # Bir timecode'da TEK müzik track'i: bizim sese bakan ilk track kalır (adı yazılır), kopyalar ve başka
    # şarkıların müzik track'leri silinir (v5'te her gönderimde yeni track ekleniyor, sesler üst üste çalıyordu).
    # İki komut (MA3 ~1830 karakterden uzun Lua satırını kesiyor): 1) ses Sounds havuzunda yoksa içe al  2) timecode'da tek müzik track'i
    bas_ = "local ok,e=pcall(function() " + _TC_YARDIM.split(" local function TB")[0] + " " + f"local ad='{ad}' " + \
           ("local function BUL() local ok2,sp=pcall(function() return ShowData().MediaPools.Sounds end) if not ok2 or not sp then return nil end "
            "for _,x in ipairs(K(sp)) do if string.lower(x.name or '')==string.lower(ad) then return x end end return nil end ")
    kod1 = (bas_ + "local snd=BUL() "
            f"if not snd then Cmd('Delete Timecode {g} /nc') Cmd('ChangeDestination Root') Cmd('Store Timecode {g} /nc') "
            f"local o=DataPool().Timecodes[{g}] local i1,r=false,nil if o then i1,r=pcall(function() return o:Import('{kdir}','{dosya}.xml') end) end "
            f"P('muzik ice aliniyor ({dosya}, {mb:.1f} MB): '..tostring(i1 and r)) snd=BUL() "
            f"if not snd then Cmd('Delete Timecode {g} /nc') Cmd('Import Library \\034{dosya}\\034 At Timecode {g} /nc') snd=BUL() end end "
            f"Cmd('Delete Timecode {g} /nc') "
            "if not snd then P('muzik Sounds havuzuna girmedi: onPC yi kapatip acip tekrar deneyin; olmazsa Third Party Software EULA onayli mi?') end "
            "end) if not ok then Printf('MuzikAnaliz canli hata (muzik ice alma): '..tostring(e)) end")
    # Bir timecode'da TEK müzik track'i: bizim sese bakan ilk track kalır (adı yazılır), kopyalar ve başka
    # şarkıların müzik track'leri silinir (v5'te her gönderimde yeni track ekleniyor, sesler üst üste çalıyordu).
    kod = (bas_ + f"local tad='{tad}' local tc=DataPool().Timecodes[{int(tc)}] if not tc then return end local snd=BUL() if not snd then return end "
           "local function SES(x) local ok3,c=pcall(function() return x.target:GetClass() end) local n=tostring(x.name or '') "
           "return (ok3 and c=='Sound') or n:find('^MUZIK ')~=nil or n:find('^%[')~=nil end "
           "local kalan=nil local sil={} "
           "for _,gr in ipairs(K(tc)) do for _,t in ipairs(K(gr)) do if SES(t) then "
           "local ok4,ayni=pcall(function() return t.target==snd end) "
           "if kalan==nil and ok4 and ayni then kalan=t else sil[#sil+1]=t end end end end "
           "for i=#sil,1,-1 do Cmd('Delete '..sil[i]:ToAddr()..' /nc') end "
           "if #sil>0 then P(#sil..' fazla / eski muzik track\\'i silindi') end "
           "if kalan then kalan:Set('Name',tad) P('muzik zaten timecode icinde (tek track)') return end "
           "local gr=K(tc)[1] or tc:Append('TrackGroup') gr=K(tc)[1] or gr "
           "local t=gr:Append('Track') t:Set('Name',tad) t:Set('Target',snd) if #K(t)==0 then pcall(function() t:Append('TimeRange') end) end "
           "P('muzik timecode {tc} icine eklendi') "
           "end) if not ok then Printf('MuzikAnaliz canli hata (muzik): '..tostring(e)) end").replace("{tc}", str(int(tc)))
    # TIME SHIFT: müziğin timecode'daki başlangıcı = müzik ofseti (ayrı komut: MA3 ~2000 karakterden uzun Lua satırını keser).
    # Önce iç birim RawStart (saniye * 2^24, marker'larda tutuyor), olmazsa Start. Konsolda denenecek.
    ofs = float(spec.get("muzik_ofset") or 0)
    bas = ("local ok,e=pcall(function() " + _K_TANIM + f"local tc=DataPool().Timecodes[{int(tc)}] if not tc then return end local O={ofs:.3f} "
           "for _,g in ipairs(K(tc)) do for _,t in ipairs(K(g)) do local ok2,c=pcall(function() return t.target:GetClass() end) "
           "if (ok2 and c=='Sound') or tostring(t.name or ''):find('^MUZIK ') then local r=K(t)[1] if r then "
           "if not pcall(function() r:Set('RawStart',math.floor(O*16777216+0.5)) end) then pcall(function() r:Set('Start',string.format('%.3f',O)) end) end "
           "Printf('MuzikAnaliz canli: muzik baslangici '..O..' sn') end end end end "
           "end) if not ok then Printf('MuzikAnaliz canli hata (muzik baslangici): '..tostring(e)) end")
    return [_lua(kod1), _lua(kod), _lua(bas)], "müzik" + (f" ({ofs:+.2f} sn)" if ofs else "")


def _ses_uzak(tc, spec, yol, outdir=None, ses_var=None, sinir=1600):
    """Uzak konsol: ses dosyası konsolun diskine Lua satırlarıyla parça parça yazılır (io.open 'ab'), oradan geçici
    timecode'a içe alınır (yerel yolla aynı: Import(klasör, dosya) -> Sounds havuzu), sonra timecode'a bağlanır.
    ses_var=True: konsolun Sounds havuzunda zaten var (ses_uzakta_var sordu): yalnız bağlanır, dosya gitmez."""
    import os
    import ma3
    import ses as _ses
    try:
        yol = _ses.konsol_mp3_uzak(yol)
    except Exception:
        pass
    ad, tad = ma3.ses_ad(yol), ma3.muzik_track_ad(yol)
    g = SES_GECICI_TC
    out, notu = [], "müzik (konsolda vardı, bağlandı)" if ses_var else "⚠ müzik: konsoldan cevap gelmedi, gönderilmedi (Sounds havuzunda varsa bağlandı)"
    if ses_var is False:  # yalnız konsol "yok" dediyse gider (cevap gelmezse her Live gönderiminde binlerce satır gitmesin)
        d = os.path.join(outdir or os.path.dirname(yol), ".onbellek")
        os.makedirs(d, exist_ok=True)
        dosya = "ma_ses4u_" + "".join(c if (c.isascii() and c.isalnum()) else "_" for c in ad)[:40] + ".xml"
        fp = os.path.join(d, dosya)
        if not os.path.isfile(fp) or os.path.getmtime(fp) < os.path.getmtime(yol):
            ma3.ses_tc_xml(yol, float(spec.get("sure") or 0), fp)
        metin = open(fp, encoding="utf-8").read().replace("\r", "")
        # konsolda yazılacak klasör: %TEMP% (onPC), yoksa MA3 kütüphanesi (konsol)
        out.append(_lua("MZS={d=(os.getenv('TEMP') or os.getenv('TMP') or '') } if MZS.d=='' then pcall(function() MZS.d=GetPath(Enums.PathType.Library) end) end "
                        f"MZS.d=string.gsub(MZS.d or '.','\\\\','/')..'/' MZS.f='{dosya}' local f=io.open(MZS.d..MZS.f,'wb') if f then f:close() MZS.ok=true "
                        "Printf('MuzikAnaliz: muzik konsola yaziliyor: '..MZS.d..MZS.f) else MZS.ok=false Printf('MuzikAnaliz: muzik dosyasi yazilamadi: '..MZS.d) end"))
        bas_k, son_k = "if MZS and MZS.ok then local f=io.open(MZS.d..MZS.f,'ab') f:write('", "') f:close() end"
        oda = sinir - len(bas_k) - len(son_k) - 10

        def kac(t):
            return t.replace("\\", "\\\\").replace("'", "\\'").replace('"', "\\034").replace("\n", "\\n")
        i = 0
        while i < len(metin):
            n = oda
            while len(kac(metin[i:i + n])) > oda:
                n = max(1, n - max(1, (len(kac(metin[i:i + n])) - oda)))
            out.append(_lua(bas_k + kac(metin[i:i + n]) + son_k))
            i += n
        out.append(_lua("local ok,e=pcall(function() if not (MZS and MZS.ok) then return end "
                        f"Cmd('Delete Timecode {g} /nc') Cmd('ChangeDestination Root') Cmd('Store Timecode {g} /nc') "
                        f"local o=DataPool().Timecodes[{g}] local r=o and o:Import(MZS.d,MZS.f) Cmd('Delete Timecode {g} /nc') "
                        "pcall(function() os.remove(MZS.d..MZS.f) end) Printf('MuzikAnaliz: muzik ice alindi: '..tostring(r)) end) "
                        "if not ok then Printf('MuzikAnaliz hata (uzak muzik ice alma): '..tostring(e)) end"))
        notu = f"müzik konsola ağdan gönderildi ({os.path.getsize(yol) / 2**20:.1f} MB, {len(out)} parça)"
    kod = (f"local ok,e=pcall(function() local ad='{ad}' local sp=ShowData().MediaPools.Sounds local snd=nil "
           "for _,x in ipairs(sp:Children()) do if string.lower(x.name or '')==string.lower(ad) then snd=x end end "
           "if not snd then Printf('MuzikAnaliz: muzik ('..ad..') Sounds havuzunda yok') return end "
           f"local tc=DataPool().Timecodes[{int(tc)}] if not tc then return end "
           "for _,g in ipairs(tc:Children()) do for _,t in ipairs(g:Children()) do local ok2,c=pcall(function() return t.target==snd end) if ok2 and c then return end end end "
           f"local g=tc:Children()[1] or tc:Append('TrackGroup') g=tc:Children()[1] or g local t=g:Append('Track') t:Set('Name','{tad}') t:Set('Target',snd) "
           "if #t:Children()==0 then pcall(function() t:Append('TimeRange') end) end Printf('MuzikAnaliz: muzik timecode icine eklendi') "
           "end) if not ok then Printf('MuzikAnaliz hata (uzak muzik): '..tostring(e)) end")
    out.append(_lua(kod))
    return out, notu


def ses_uzakta_var(baglanti, outdir, dinle_port=8001, osc_satir=2, sure=2.5):
    """Uzak konsolun Sounds havuzunda bu şarkının sesi var mı (SendOSC ile cevap). True / False, cevap yoksa None.
    Başka gönderim sürerken (8001 portu onda) sorulmaz: None."""
    import os
    import ma3
    import serit
    import ses as _ses
    try:
        yol = serit.yukle(os.path.join(outdir, "seritler.json")).get("mp3") or ""
        if not os.path.isfile(yol):
            return None
        ad = ma3.ses_ad(_ses.konsol_mp3_uzak(yol))
    except Exception:
        return None
    if not _GONDERIM.acquire(blocking=False):
        return None
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", int(dinle_port)))
        s.settimeout(0.25)
        osc_hazirla(baglanti, dinle_port)
        jeton = str(int(time.time() * 1000) % 1000000)
        baglanti.komut(_lua(f"local v='0' pcall(function() for _,x in ipairs(ShowData().MediaPools.Sounds:Children()) do "
                            f"if string.lower(x.name or '')==string.lower('{ad}') then v='1' end end end) "
                            f"Cmd('SendOSC '..(MZO or {int(osc_satir)})..' \\034/muzik/ack,s,s{jeton}'..v..'\\034')"))
        bitis = time.monotonic() + sure
        while time.monotonic() < bitis:
            try:
                p, _ = s.recvfrom(65535)
                adres, args = osc_coz(p)
            except Exception:
                continue
            if adres.endswith("/muzik/ack") and args and str(args[0]).startswith("s" + jeton):
                return str(args[0])[-1] == "1"
        return None
    except OSError:
        return None
    finally:
        s.close()
        _GONDERIM.release()


def _eski_track_sil(tc, adlar):
    liste = ",".join("'" + a.replace("'", "") + "'" for a in adlar[:60])
    return _lua("local ok,e=pcall(function() " + _TC_YARDIM.split(" local function TB")[0] + " " +
                f"local sil={{}} for _,a in ipairs({{{liste}}}) do sil[a]=true end local tc=DataPool().Timecodes[{int(tc)}] if not tc then return end local n=0 "
                "for _,g in ipairs(K(tc)) do local c=K(g) for i=#c,1,-1 do if sil[c[i].name or ''] then Cmd('Delete '..c[i]:ToAddr()..' /nc') n=n+1 end end end "
                "if n>0 then P(n..' eski track silindi (exe\\'de kaldirilan seritler)') end "
                "end) if not ok then Printf('MuzikAnaliz canli hata (eski track): '..tostring(e)) end")


SON_SIRA = {}  # son gönderimde şeritlere verilen kalıcı sıralar (editör kendi verisine işler)
_APP = {"bolum": 950}  # bölüm renklerinin Appearance başlangıcı (gönderirken app_base + 49)


def setlist_tc_komutu(tc, out_tc, slot=1):
    """Şarkı setlistte ise: timecode o TC Slot'u (LTC girişi) izler, Offset = setlistteki Out TC, Auto Start / Stop açık,
    aralık bitince açtığı playback'ler kapanır. Özellik önce nesneye yazılır, olmazsa komut satırından."""
    hms = str(out_tc or "").strip()
    if not re.fullmatch(r"\d{1,2}:\d{2}:\d{2}:\d{2}", hms):
        return None
    sa, dk, sn = (int(x) for x in hms.split(":")[:3])
    # konsolda denendi: "1h" tutuyor, "01:00:00:00" illegal value
    ofs = (f"{sa}h" if sa else "") + (f"{dk}m" if dk else "") + (f"{sn}s" if sn else "") or "0s"
    ozl = [("TCSlot", [str(int(slot))]), ("AutoStart", ["Yes"]), ("AutoStop", ["Yes"]),
           ("SwitchOff", ["Playbacks Off"]), ("OffsetTCSlot", [ofs, str(sa * 3600 + dk * 60 + sn)])]
    # önce komut satırı (konsolda denenmiş yol), olmazsa nesneye yazma
    k = [f"local t=DataPool().Timecodes[{int(tc)}] if not t then return end local bad={{}} "
         "local function OK(r) r=string.lower(tostring(r or 'ok')) return r=='ok' or r=='' end "
         "local function Y(ad,vs) for _,v in ipairs(vs) do "
         f"if OK(Cmd('Set Timecode {int(tc)} Property \\034'..ad..'\\034 \\034'..v..'\\034')) then return end "
         "if pcall(function() t[ad]=v end) then return end end bad[#bad+1]=ad end "]
    for ad, vs in ozl:
        k.append("Y('%s',{%s}) " % (ad, ",".join("'%s'" % v for v in vs)))
    k.append(f"if #bad>0 then ErrPrintf('MuzikAnaliz: timecode {int(tc)} ayari yazilamadi: '..table.concat(bad,', ')) "
             f"else Printf('MuzikAnaliz: timecode {int(tc)} TC Slot {int(slot)}, offset {hms}, Auto Start/Stop acik') end")
    return _lua("".join(k))


def gonderilmis_say(outdir, data):
    """MA3'ten alınan şeritler konsolda zaten var: gönderim kaydına yazılır ki Update onları
    "hiç gönderilmemiş" sanıp yeniden göndermeye kalkmasın."""
    import os
    import json as _js
    import serit
    spec = serit.ma3_spec(data)
    tc = int((data.get("ma3") or {}).get("tc_no") or spec["tc_no"])
    kayit = os.path.join(outdir, ".onbellek", f"ma3_gonderilen_{tc}.json")
    os.makedirs(os.path.dirname(kayit), exist_ok=True)
    _js.dump([_ad_temiz(x.get("satir") or x["ad"]) for x in spec["sequenceler"]], open(kayit, "w", encoding="utf-8"),
             ensure_ascii=False)


def gonderim_plani(outdir, tc_no=None):
    """Update onay penceresi için (hiçbir şey göndermez): bu timecode'a daha önce gönderilmiş şerit kaydı var mı,
    hangi şeritler bu bilgisayardan hiç gönderilmemiş görünüyor (Update bunları da gönderirdi)."""
    import os
    import json as _js
    import serit
    data = serit.yukle(os.path.join(outdir, "seritler.json"))
    spec = serit.ma3_spec(data)
    tc = int(tc_no or (data.get("ma3") or {}).get("tc_no") or spec["tc_no"])
    kayit = os.path.join(outdir, ".onbellek", f"ma3_gonderilen_{tc}.json")
    try:
        onceki = _js.load(open(kayit, encoding="utf-8"))
        var = True
    except Exception:
        onceki, var = [], False
    adlar = [(x.get("satir") or x["ad"]) for x in spec["sequenceler"]]
    return {"tc": tc, "kayit_var": var, "ilk_kez": [a for a in adlar if _ad_temiz(a) not in onceki]}


def canli_tc_komutlari(outdir, seritler=None, tc_no=None, ofset_kare=0, bitis=None, parca=60, sinir=1400, numara=None,
                       setlist_tc=None, tc_slot=1, ilk_kez=True, bolum=True, uzak=False, ses_var=None, ses=True):
    """Seçili şeritler (ad listesi, None = hepsi) için konsola gidecek Lua komutları ve özet."""
    import os
    import serit
    data = serit.yukle(os.path.join(outdir, "seritler.json"))
    # "MA3'e gönder" penceresinde sorulan numaralar: timecode, ilk sequence, ilk appearance (şarkıya kaydedilir)
    if numara:
        data.setdefault("ma3", {}).update({k: int(v) for k, v in numara.items() if k in ("tc_no", "seq_base", "app_base") and str(v).strip().isdigit()})
        if "ofset_kare" in numara:  # şarkının global ofseti (kare, eksi olabilir); boş = Ayarlar'daki
            try:
                data["ma3"]["ofset_kare"] = max(-300, min(300, int(numara["ofset_kare"])))
            except (TypeError, ValueError):
                data["ma3"].pop("ofset_kare", None)
        tc_no = data["ma3"].get("tc_no") or tc_no
    yol = os.path.join(outdir, "seritler.json")
    if serit.ma3_sira_ata(data) or numara:  # kalıcı sequence sıraları / numaralar şarkıya yazılır
        try:
            serit.kaydet(data, yol)
        except OSError:
            pass
    SON_SIRA.clear()
    SON_SIRA.update({"seritler": {L["id"]: L["ma3_sira"] for L in data["seritler"] if "ma3_sira" in L and L.get("id")},
                     "ma3": data.get("ma3", {})})
    spec = serit.ma3_spec(data)
    app0 = int(spec.get("app_base") or 901) - 1
    _APP["bolum"] = app0 + 50
    tc = int(tc_no or spec["tc_no"])
    bitis = bitis or spec.get("bitis", "off")
    if isinstance(data.get("ma3", {}).get("ofset_kare"), int):
        ofset_kare = data["ma3"]["ofset_kare"]
    ofs = (ofset_kare or 0) / 30.0
    istek = None if seritler is None else {str(x) for x in seritler}
    out, ozet = [], []
    # timecode konsolda yoksa şarkının adıyla kurulur (varsa adına dokunulmaz: kullanıcı değiştirmiş olabilir)
    tc_ad = _ad_temiz(spec.get("tc_ad") or spec.get("parca") or "")
    out.append(_lua(f"if not DataPool().Timecodes[{tc}] then Cmd('Store Timecode {tc} /nc') "
                    f"Cmd('Label Timecode {tc} \\034{tc_ad}\\034') Printf('MuzikAnaliz canli: timecode {tc} {tc_ad} kuruldu') end"))
    # Exe'de silinen / adı değişen / tiki kaldırılan şeritlerin konsoldaki eski track'leri silinir
    # (yalnız exe'nin daha önce bu timecode'a gönderdiği adlar; kullanıcının kendi track'lerine dokunulmaz)
    import json as _js
    kayit = os.path.join(outdir, ".onbellek", f"ma3_gonderilen_{tc}.json")
    simdiki = [_ad_temiz(x.get("satir") or x["ad"]) for x in spec["sequenceler"]]
    try:
        onceki = _js.load(open(kayit, encoding="utf-8"))
    except Exception:
        onceki = []
    giden = [a for a in onceki if a not in simdiki]
    if giden:
        out.append(_eski_track_sil(tc, giden))
        ozet.append(f"{len(giden)} eski track silindi")
    try:
        os.makedirs(os.path.dirname(kayit), exist_ok=True)
        # kayıt: bu timecode'a gerçekten gönderilmiş adlar. Daha önce hiç gitmemiş şerit (ör. hiç değişmediği için
        # yalnız değişenler gönderilirken atlanan ANA) bu gönderime kendiliğinden eklenir.
        # ilk_kez=False: kullanıcı Update penceresinde "konsolda zaten var" dedi: yalnız değişenler gider, hepsi gönderilmiş sayılır
        if istek is not None and ilk_kez:
            istek |= {a for a in simdiki if a not in onceki}
        _js.dump([a for a in simdiki if istek is None or not ilk_kez or a in onceki or a in istek], open(kayit, "w", encoding="utf-8"), ensure_ascii=False)
    except OSError:
        pass
    yeni_yol = os.path.join(outdir, ".onbellek", f"ma3_yeni_cue_{tc}.json")  # exe'nin MA3'ten gelen sequence'lere açtığı cue'lar
    try:
        yeni_kayit = _js.load(open(yeni_yol, encoding="utf-8"))
    except Exception:
        yeni_kayit = {}
    # exe'nin kurduğu sequence'lerde son gönderilen cue'lar (no -> [ad, fade, çıkış, komut]): ikinci gönderimden sonra
    # konsoldaki cue'lara yalnız değişen gider (ad / fade elle değiştirildiyse ezilmez), elle eklenen cue'lar silinmez
    cue_yol = os.path.join(outdir, ".onbellek", f"ma3_cue_kayit_{tc}.json")
    try:
        cue_kayit = _js.load(open(cue_yol, encoding="utf-8"))
    except Exception:
        cue_kayit = {}
    # şerit başına son gönderilen timecode olayları: Update'te sayı aynıysa yalnız değişen olaylar yerinde düzeltilir
    olay_yol = os.path.join(outdir, ".onbellek", f"ma3_olay_kayit_{tc}.json")
    try:
        olay_kayit = _js.load(open(olay_yol, encoding="utf-8"))
    except Exception:
        olay_kayit = {}
    bolum_app = _bolum_app_kur(spec, out)  # bölüm renkleri her gönderimde (hangi şerit giderse gitsin) önce kurulur
    for i, s in enumerate(spec["sequenceler"], 1):
        ad = s.get("satir") or s["ad"]
        renk_k = _renk_komutlari(s, app0 + 1 + s.get("sira", i - 1), bolum_app)  # paketle aynı Appearance numaraları (900 + sıra, bölümler 950+)
        if istek is not None and ad not in istek:
            continue
        olaylar = []
        for kind, t, cue_no, _cad, *durum in s["olaylar"]:
            t = max(0.0, t + ofs)
            if kind == "goto":
                olaylar.append((t, "Goto", cue_no))
            elif kind == "off":
                olaylar.append((t, "Off", 1))
            elif kind == "top":
                olaylar.append((t, "Top", 1))
            elif kind in ("flash", "temp", "swap", "toggle"):
                tok = {"flash": "Flash", "swap": "Swap", "toggle": "Toggle"}.get(kind, "Temp")
                if durum and durum[0] == "Off":
                    tok = "Off" if bitis == "off" else tok
                olaylar.append((t, tok, 1))
            else:
                olaylar.append((t, "Go+", 0))
        olaylar.sort(key=lambda e: e[0])  # konsolda da zaman sırasıyla: olay sırası = liste sırası
        a = _ad_temiz(ad)
        simdi_no = {_cue_no(c) for c in s["cues"]}
        sil = [k for k in s.get("cue_sil") or [] if k not in simdi_no]
        if s.get("koru"):  # MA3'ten gelen sequence: yalnız exe'nin açtığı cue'lar, exe'de artık yoksa konsoldan da silinir
            acilan = [_cue_no(k) for k in yeni_kayit.get(s["ad"], [])]
            sil += [k for k in acilan if k not in simdi_no and k not in sil]
            # yalnız ara numaralar (1.5): tam sayılı cue konsolda zaten olabilir (ör. ADIM 3), exe açmamış olabilir, silinmesin
            yeni_kayit[s["ad"]] = sorted({k for k in acilan if k in simdi_no} | {_cue_no(c) for c in s["cues"] if c.get("yeni") and not isinstance(_cue_no(c), int)})
        out.append(_seq_kur(s["no"], s["ad"], s["cues"], s.get("restart"), sil))
        def _cz(c):
            return [_ad_temiz(c.get("ad") or ""), round(float(c.get("fade") or 0), 3), round(float(c.get("cikis") or 0), 3), str(c.get("komut") or "")]
        once = None if s.get("koru") or s.get("seq_sifirla") else cue_kayit.get(s["ad"])  # seq_sifirla: ilk gönderim gibi, fazlalar yedeklenip silinir
        if not s.get("koru"):  # MA3'ten alınan sequence'in konsoldaki cue'ları (TC'de geçmeyenler de) silinmez
            if once is None:  # ilk gönderim: sequence exe'nin yapısına getirilir (fazla cue'lar yedeklenip silinir)
                out.append(_seq_yedek(s["ad"], s["cues"]))
            elif any(o[1] == "Go+" for o in olaylar):
                # Go+ sırayla gider: exe'nin daha önce gönderip artık kullanmadığı cue'lar kalırsa sıra kayar; yalnız onlar silinir (yedekle)
                izin = [_cue_no(float(k)) for k in once if _cue_no(float(k)) not in simdi_no]
                if izin:
                    out.append(_seq_yedek(s["ad"], s["cues"], izin))
            # Goto ile giden sequence: cue yalnız Update penceresinde 'Sil' denirse silinir (cue_sil), Tut denilen konsolda kalır
            cue_kayit[s["ad"]] = {str(_cue_no(c)): _cz(c) for c in s["cues"]}
        degisen = (lambda c: True) if once is None else (lambda c: once.get(str(_cue_no(c))) != _cz(c))
        out.extend(renk_k)
        if renk_k and not any("renk kontrol" in x for x in out):
            ano = app0 + 1 + s.get("sira", i - 1)
            out.append(_lua("local ok,e=pcall(function() " + _K_TANIM + _QA + f"local a=ShowData().Appearances[{ano}] local q=QA('{_ad_temiz(s['ad'])}') "
                            f"Printf('MuzikAnaliz canli: renk kontrol: appearance {ano} '..(a and ((a.name or '')..' R'..tostring(a.backr or a.BackR)) or 'YOK')"
                            "..' / sequence '..tostring(q and q.no)..' appearance: '..tostring(q and (q.appearance or q.Appearance) or 'sequence yok')) end) "
                            "if not ok then Printf('MuzikAnaliz canli: renk kontrol hata: '..tostring(e)) end"))
        yeni_ol = [[round(e[0], 3), e[1], _cue_no(e[2])] for e in olaylar]
        eski_ol = olay_kayit.get(a) if istek is not None and a in onceki else None  # MA3'e gönder (hepsi): satır baştan yazılır
        degis = None
        if eski_ol is not None and len(eski_ol) == len(yeni_ol):
            degis = [(k, olaylar[k]) for k in range(len(yeni_ol)) if list(eski_ol[k]) != yeni_ol[k]]
            if len(degis) > max(12, len(yeni_ol) // 3):  # çok şey değişmiş (ör. ofset): satır baştan yazılır
                degis = None
        sil_ekle = _tc_sil(tc, a, len(olaylar), s["ad"], app0 + 1 + s.get("sira", i - 1) if len(s.get("renk") or "") == 7 else 0)
        if degis is not None:
            out.append(sil_ekle[0])  # track / hedef / renk kontrolü; eski olaylar silinmez
            k = 0
            while k < len(degis):  # Lua satırı karakter sınırını aşmasın
                n = len(degis) - k
                while n > 1 and len(_tc_duzelt(tc, a, len(olaylar), degis[k:k + n])) > sinir:
                    n -= 1
                out.append(_tc_duzelt(tc, a, len(olaylar), degis[k:k + n]))
                k += n
            if degis:
                ozet.append(f"{a}: {len(degis)} olay düzeltildi")
        else:
            out.extend(sil_ekle)
            # MA3 komut satırı uzun Lua satırlarını kesiyor (~2000+ karakter): parçalar karakter sınırına göre bölünür
            i = 0
            while i < len(olaylar):
                n = min(parca, len(olaylar) - i)
                while n > 1 and len(_tc_ekle(tc, a, olaylar[i:i + n])) > sinir:
                    n -= max(1, n // 5)
                out.append(_tc_ekle(tc, a, olaylar[i:i + n]))
                i += n
        olay_kayit[a] = yeni_ol
        out += _seq_cmd(s["ad"], [("Label ", f" Cue {c['no']} \\034{_ad_temiz(c['ad'])}\\034") for c in s["cues"] if (not s.get("koru") and degisen(c)) or c.get("yeni")]
                        + ([("Set ", f" Cue {c['no']} Property \\034Command\\034 \\034{(c.get('komut') or '').replace(chr(39), '').replace(chr(92), '')[:80]}\\034") for c in s["cues"] if degisen(c)]
                           if s.get("komut_var") else [])
                        # fade: CueInFade / CueOutFade anahtar kelimesiyle (Set ... Property "CueInFade" MA3'te Illegal property veriyordu)
                        # fade: exe'de verilen (ANA fade'i, kısa yazım <5> <4B> <TimeToNext>); konsoldan gelen sequence'te yalnız kısa yazımla verilen
                        + [("", f" Cue {c['no']} CueInFade {float(c['fade']):.2f}") for c in s["cues"]
                           if (c.get("fade") or 0) > 0 and ((not s.get("koru") and degisen(c)) or (s.get("koru") and c.get("kisa_fade")))]
                        + [("", f" Cue {c['no']} CueOutFade {float(c['cikis']):.2f}") for c in s["cues"] if c.get("cikis") and degisen(c)])  # cue adları da güncel kalsın
        ozet.append(f"{a}: {len(olaylar)} olay")
    try:
        _js.dump(yeni_kayit, open(yeni_yol, "w", encoding="utf-8"), ensure_ascii=False)
        _js.dump(cue_kayit, open(cue_yol, "w", encoding="utf-8"), ensure_ascii=False)
        _js.dump(olay_kayit, open(olay_yol, "w", encoding="utf-8"), ensure_ascii=False)
    except OSError:
        pass
    if not ses:  # "Müziği de gönder" kapalı: mp3 konsola gitmez
        ozet.append("müzik gönderilmedi (kutu kapalı)")
    else:  # müzik her gönderimde kontrol edilir: timecode'da yoksa eklenir, varsa dokunulmaz (eskiden yalnız bütün şeritler giderken)
        try:
            sk, notu = ses_komutlari(outdir, tc, data, spec, uzak=uzak, ses_var=ses_var)
        except Exception as e:
            sk, notu = [], f"müzik eklenemedi: {e}"
        out += sk
        ozet.append(notu)
    if spec.get("bolumler") and (bolum or seritler is None):  # Update'te yalnız bölümler değiştiyse (bolum=False: dokunulmaz); bölüm marker'ları her gönderimde (Live'da tek şerit gitse de) tazelenir; az komut bölüm marker'ları da (renkli, bölüm bölüm)
        out += _marker_komutlari(tc, spec["bolumler"], bolum_app, ofs)
        ozet.append(f"{len(spec['bolumler'])} bölüm marker")
    # satır sırası her gönderimde: en üstte bölümler (marker), hemen altında müzik, sonra şeritler exe'deki sırayla
    out.append(_sira_kur(tc, [_ad_temiz(x.get("satir") or x["ad"]) for x in spec["sequenceler"]]))
    if setlist_tc:  # şarkı setlistte: timecode setlistteki saatten LTC ile kendiliğinden başlar / durur
        k = setlist_tc_komutu(tc, setlist_tc, tc_slot)
        if k:
            out.append(k)
            ozet.append(f"TC Slot {int(tc_slot)}, offset {setlist_tc} (setlistteki gibi)")
    return out, ozet, tc


def _sira_kur(tc, adlar):
    """Timecode içindeki track sırası: müzik (hedefi Sound olan track) 1. sırada, ardından şeritler 'adlar' sırasıyla,
    kalanlar en sonda. Move ile tek tek yer değiştirir; her adımda liste yeniden okunur (Move yer takası da yapsa
    araya sokma da yapsa sonuç aynı). Marker satırı (Bolumler) hep en üstte kalır, ona dokunulmaz."""
    liste = ",".join("'" + a.replace("'", "")[:40] + "'" for a in adlar[:60])
    return _lua("local ok,e=pcall(function() " + _TC_YARDIM.split(" local function TB")[0] + " " +
                f"local tc=DataPool().Timecodes[{int(tc)}] if not tc then return end local g=K(tc)[1] if not g then return end "
                "local function MT(x) local ok,c=pcall(function() return x:GetClass() end) return (x.name or '')=='Bolumler' or (ok and c=='MarkerTrack') end "
                "local function SES(x) local ok,c=pcall(function() return x.target:GetClass() end) return (ok and c=='Sound') or tostring(x.name or ''):find('^%[')~=nil or tostring(x.name or ''):find('^MUZIK ')~=nil end "
                "local function TR() local r={} for _,x in ipairs(K(g)) do if not MT(x) then r[#r+1]=x end end return r end "
                f"local ist={{{liste}}} local pos,n=1,0 "
                "local function YER(f) local t=TR() for i=pos,#t do if f(t[i]) then if i~=pos then Cmd('Move '..t[i]:ToAddr()..' At '..t[pos]:ToAddr()) n=n+1 end pos=pos+1 return end end end "
                "YER(SES) for _,a in ipairs(ist) do YER(function(x) return (x.name or '')==a end) end "
                "local s={} for _,x in ipairs(TR()) do s[#s+1]=tostring(x.name) end "
                "P('timecode sirasi'..(n>0 and (' duzeltildi ('..n..' tasima)') or ' dogru')..': '..table.concat(s,' | ')) "
                "end) if not ok then Printf('MuzikAnaliz canli hata (sira): '..tostring(e)) end")


def _marker_komutlari(tc, bolumler, bolum_app, ofs=0.0, parca=5):
    """Timecode'un ilk grubunda 'Bolumler' MarkerTrack: eskisi temizlenir, her bölüm bir marker (ad, başlangıç, süre, renk)."""
    out = []
    ilk = _lua("local ok,e=pcall(function() " + _TC_YARDIM.split(" local function TB")[0] + " " +
               f"local tc=DataPool().Timecodes[{tc}] if not tc then return end local g=K(tc)[1] if not g then return end "
               "local function MT(x) local ok,c=pcall(function() return x:GetClass() end) return (x.name or '')=='Bolumler' or (ok and c=='MarkerTrack') end local m=nil local fazla={} "
               "for _,x in ipairs(K(g)) do if MT(x) then if m then fazla[#fazla+1]=x else m=x end end end "
               "for i=#fazla,1,-1 do Cmd('Delete '..fazla[i]:ToAddr()..' /nc') end if #fazla>0 then P(#fazla..' fazla marker satiri silindi') end "
               "if not m then m=g:Append('MarkerTrack') if not m then local c=K(g) m=c[#c] end m:Set('Name','Bolumler') P('Bolumler marker satiri acildi') end "
               "local c=K(m) for i=#c,1,-1 do Cmd('Delete '..c[i]:ToAddr()..' /nc') end "
               "end) if not ok then Printf('MuzikAnaliz canli hata (marker): '..tostring(e)) end")
    out.append(ilk)
    L = []
    for b in bolumler:
        hx = b.get("renk") or ""
        an = bolum_app.get(hx, 0) if len(hx) == 7 else 0
        if len(hx) == 7 and not an:  # ANA şeridi yoksa bölüm rengi burada kurulur
            an = bolum_app[hx] = max(bolum_app.values(), default=_APP['bolum']) + 1
            r, g_, bb = (int(hx[k:k + 2], 16) for k in (1, 3, 5))
            out += [f'Store Appearance {an} "Bolum {_ad_temiz(b["ad"])}" /o /nc',
                    f'Set Appearance {an} Property "BackR" {r}', f'Set Appearance {an} Property "BackG" {g_}',
                    f'Set Appearance {an} Property "BackB" {bb}', f'Set Appearance {an} Property "BackAlpha" 255',
                    f'Set Appearance {an} Property "Color" "{r / 255:.3f},{g_ / 255:.3f},{bb / 255:.3f},1"']
        rk = ",".join(f"{int(hx[k:k + 2], 16) / 255:.2f}" for k in (1, 3, 5)) + ",1" if len(hx) == 7 else ""
        L.append((max(0.0, b["bas"] + ofs), max(0.1, b["bit"] - b["bas"]), _ad_temiz(b["ad"])[:24], an, rk))
    for i in range(0, len(L), parca):
        ev = ",".join("{%.3f,%.3f,'%s',%d,'%s'}" % x for x in L[i:i + parca])
        out.append(_lua(
            "local ok,e=pcall(function() " + _TC_YARDIM.split(" local function TB")[0] + " " +
            f"local tc=DataPool().Timecodes[{tc}] if not tc then return end local g=K(tc)[1] if not g then return end "
            "local function MT(x) local ok,c=pcall(function() return x:GetClass() end) return (x.name or '')=='Bolumler' or (ok and c=='MarkerTrack') end local m=nil for _,x in ipairs(K(g)) do if MT(x) then m=x break end end if not m then P('marker satiri bulunamadi') return end "
            f"for _,x in ipairs({{{ev}}}) do local k=m:Append('Marker') if not k then local c=K(m) k=c[#c] end k:Set('Name',x[3]) "
            # MA3 marker: saniye 'Start' (iç birim RawStart = saniye * 2^24; konsolda denendi, ikisi de tutuyor)
            "pcall(function() k:Set('Duration',string.format('%.3f',x[2])) end) "
            "if not pcall(function() k:Set('RawStart',math.floor(x[1]*16777216+0.5)) end) then pcall(function() k:Set('Start',string.format('%.3f',x[1])) end) end "
            # renk: Appearance bağla, olmazsa marker'ın kendi Color özelliği (bölüm rengi editördeki gibi)
            "if x[4]>0 then Cmd('Assign Appearance '..x[4]..' At '..k:ToAddr()) pcall(function() k:Set('Appearance',ShowData().Appearances[x[4]]) end) end "
            "if x[5]~='' then pcall(function() k:Set('Color',x[5]) end) end end "
            + ("local k=K(m)[1] if k then P('marker 1: start='..(tonumber((k:Get('RawStart'))) or 0)/16777216 ..' dur='..tostring(k.duration)) end " if i == 0 else "") +
            "end) if not ok then Printf('MuzikAnaliz canli hata (marker): '..tostring(e)) end"))
    return out


# ---------------- Konsoldan grup + grid + fikstür tipi okuma ----------------
# Lua kodu konsolda grupları tek tek seçer, SelectionFirst/SelectionNext ile her fikstürün grid konumunu
# (X, Y, Z) ve GetSubfixture ile FID / ad / tipini alır, SendOSC ile bu bilgisayara geri yollar.
# MA3'te ikinci bir OSC satırı: Send açık, IP = bu bilgisayar, port = dinle_port (8001). onPC aynı bilgisayardaysa
# 8000'i o tuttuğu için geri bilgi ayrı porttan gelir.
# Mesajlar: /muzik/g "no;ad"   /muzik/f "gno;sira;x;y;z;fid;tip;ad;dimmer(1/0)"   /muzik/son "n"

def hucre_fid_lua():
    """rig_oku'dan önce giden küçük tanım (satır 1800'ü geçmesin): hücrenin (subfixture) kendi FID'si yoksa
    üstteki fikstürün FID'si + sıra (Fixture 101.3 gibi). Kare kare efektler (Dolma...) hücreleri tek tek seçer."""
    return _lua(
        "MZF=function(h,fid) local ok,r=pcall(function() local s=tostring(fid or '') if s~='' and s~='None' then return fid end "
        "local yol,o='',h for _=1,4 do local p=o:Parent() local pf=p and tostring(p.fid or '') or '' local ix=nil for j,c in ipairs(p and p:Children() or {}) do if c==o then ix=j break end end "
        "if not ix then return '' end yol='.'..ix..yol if pf~='' and pf~='None' then return pf..yol end o=p end return '' end) "
        "if ok then return r or '' end return fid or '' end")


def rig_oku_lua(osc_satir=2, en_cok=60, osc_dene=True):
    return _lua(
        "local Q=string.char(34) "
        "local function T(s) return (tostring(s or ''):gsub('[,;|%c]',' '):gsub(Q,'')) end "
        # SendOSC bazı kurulumlarda reddediliyor (2.5.1 onPC: Illegal object): ilk ret sonrası OSC denenmez, satırlar
        # %TEMP%\\muzik_rig.txt dosyasına da yazılır; exe aynı bilgisayardaysa oradan okur
        f"local B={{}} local OK={'true' if osc_dene else 'false'} "
        f"local function S(a,v) B[#B+1]=a..'|'..v if OK then local r=Cmd('SendOSC '..(MZO or {int(osc_satir)})..' '..Q..'/muzik/'..a..',s,'..v..Q) "
        "if tostring(r):lower():find('illegal') then OK=false end end end "
                "local function P(f) local ok,r=pcall(f) if ok then return r end return nil end local function F(o,a) return P(function() return o[a] end) end local function N(o) return F(o,'no') or F(o,'index') end "
        "local DI=P(function() return GetAttributeIndex('Dimmer') end) "
        "local ok,e=pcall(function() "
        "for _,pn in ipairs({4,1,2,3,5,21,22,23,24,25}) do pcall(function() local m=0 "
        "for _,pr in ipairs(DataPool().PresetPools[pn]:Children()) do m=m+1 if m>250 then break end "
        "local pno=N(pr) "
        "if pno then S('p',pn..';'..pno..';'..T(pr.name)) end end end) end "

        "local gs=DataPool().Groups:Children() local n=0 "
        "for _,g in ipairs(gs) do "
        f"if n>={int(en_cok)} then break end "
        "local no=N(g) "
        "if no then n=n+1 S('g',no..';'..T(g.name)) Cmd('ClearSelection') Cmd('Group '..no) "
        "local i,x,y,z=SelectionFirst() local k=0 "
        "while i do k=k+1 local h=GetSubfixture(i) "
        "local fid=F(h,'fid') or P(function() return h:Get('FID') end) or '' "
        "if MZF then fid=MZF(h,fid) end "
        "local ad=F(h,'name') or '' "
        # Dimmer kanalı var mı (1/0); fonksiyon yoksa boş = bilinmiyor
        "local dm=GetUIChannelIndex and (P(function() return GetUIChannelIndex(i,DI) end) and 1 or 0) or '' "
        "local tip=P(function() local t=h:Get('FixtureType') return type(t)=='string' and t or t.name end) or '' "
        "S('f',no..';'..k..';'..x..';'..y..';'..z..';'..T(fid)..';'..T(tip)..';'..T(ad)..';'..dm) "
        "i,x,y,z=SelectionNext(i) end end end "
        "Cmd('ClearSelection') S('son',n) end) "
        "if not ok then Printf('MuzikAnaliz hata: '..tostring(e)) S('son','hata '..T(e)) end "
        "pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_rig.txt','w') f:write(table.concat(B,string.char(10))) f:close() end)")


def seq_cue_lua(ad, no=None, osc_satir=2, osc_dene=True):
    """Konsoldaki sequence'in cue'ları (no, ad): önce adıyla, yoksa numarasıyla bulunur. rig_oku gibi OSC + dosya."""
    a = _ad_temiz(ad or "")
    return _lua(
        "local Q=string.char(34) local function T(s) return (tostring(s or ''):gsub('[;|%c]',' '):gsub(Q,'')) end "
        f"local B={{}} local OK={'true' if osc_dene else 'false'} "
        f"local function S(a,v) B[#B+1]=a..'|'..v if OK then local r=Cmd('SendOSC '..(MZO or {int(osc_satir)})..' '..Q..'/muzik/'..a..',s,'..v..Q) "
        "if tostring(r):lower():find('illegal') then OK=false end end end "
        + _K_TANIM + _QA +
        f"local ok,e=pcall(function() local q=QA('{a}') " + (f"if not q then q=DataPool().Sequences[{int(no)}] end " if no else "") +
        "if not q then S('son','yok') return end S('q',tostring(q.no)..';'..T(q.name)) local n=0 "
        "for _,x in ipairs(K(q)) do local k=tonumber(x.no) local nm=tostring(x.name or '') "
        "if k and k>0 and nm~='OffCue' and nm~='CueZero' then n=n+1 S('c',k..';'..T(nm)) end end S('son',n) end) "
        "if not ok then S('son','hata '..T(e)) end "
        "pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_seq.txt','w') f:write(table.concat(B,string.char(10))) f:close() end)")


def seq_cue_oku(baglanti, dinle_port, ad, no=None, osc_satir=2, sure=5.0):
    """Dönüş: ({no, ad, cueler: [{no, ad}]} ya da None, hata)."""
    import os
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("0.0.0.0", int(dinle_port)))
    except OSError as e:
        return None, f"{dinle_port} portu dinlenemedi: {e}"
    s.settimeout(0.4)
    yerel = baglanti.hedef[0] in ("127.0.0.1", "localhost", "::1") or baglanti.hedef[0] in _yerel_ipler()
    dosya = os.path.join(os.environ.get("TEMP") or os.environ.get("TMP") or ".", "muzik_seq.txt")
    t0 = time.time()
    osc_hazirla(baglanti, dinle_port)
    baglanti.komut(seq_cue_lua(ad, no, osc_satir, osc_dene=not yerel))
    satirlar, bitis = [], time.monotonic() + sure
    try:
        while time.monotonic() < bitis:
            try:
                p, _ = s.recvfrom(65535)
                adres, args = osc_coz(p)
                a = adres.rsplit("/", 1)[-1]
                satirlar.append((a, str(args[0]) if args else ""))
                if a == "son":
                    break
                continue
            except socket.timeout:
                pass
            except Exception:
                continue
            try:
                if os.path.getmtime(dosya) >= t0 - 1:
                    time.sleep(0.2)
                    with open(dosya, encoding="utf-8", errors="replace") as f:
                        satirlar = [tuple(x.partition("|")[::2]) for x in f.read().splitlines()]
                    break
            except OSError:
                pass
    finally:
        s.close()
    return seq_cue_coz(satirlar)


def poz_oku_lua(preset, fidler, osc_satir=2, osc_dene=True):
    """Position preset'in her fikstürdeki Pan / Tilt değeri (yüzde, 50 = orta): preset programmer'a alınır, GetProgPhaser ile okunur."""
    fl = " + ".join(str(f) for f in fidler if re.fullmatch(r"\d+(\.\d+)?", str(f)))
    return _lua(
        "local Q=string.char(34) local function TX(s) return (tostring(s or ''):gsub('[;|%c]',' '):gsub(Q,'')) end "
        f"local B={{}} local OK={'true' if osc_dene else 'false'} "
        f"local function S(a,v) B[#B+1]=a..'|'..v if OK then local r=Cmd('SendOSC '..(MZO or {int(osc_satir)})..' '..Q..'/muzik/'..a..',s,'..v..Q) "
        "if tostring(r):lower():find('illegal') then OK=false end end end "
        f"local ok,e=pcall(function() Cmd('ClearAll') Cmd('Fixture {fl}') Cmd('At Preset 2.{int(preset)}') "
        "local PA=GetAttributeIndex('Pan') local TA=GetAttributeIndex('Tilt') local i=SelectionFirst() "
        "while i do local function V(a) local u=GetUIChannelIndex(i,a) local r=u and GetProgPhaser(u,false) return r and r[1] and (r[1].absolute or r[1].abs) end "
        "S('v',tostring(GetSubfixture(i).fid)..';'..tostring(V(PA))..';'..tostring(V(TA))) i=SelectionNext(i) end Cmd('ClearAll') S('son','ok') end) "
        "if not ok then S('son','hata '..TX(e)) end "
        "pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_poz.txt','w') f:write(table.concat(B,string.char(10))) f:close() end)")


def poz_oku(baglanti, dinle_port, preset, fidler, osc_satir=2, sure=5.0):
    """Dönüş: ({fid: [pan%, tilt%]}, hata)."""
    import os
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("0.0.0.0", int(dinle_port)))
    except OSError as e:
        return {}, f"{dinle_port} portu dinlenemedi: {e}"
    s.settimeout(0.4)
    yerel = baglanti.hedef[0] in ("127.0.0.1", "localhost", "::1") or baglanti.hedef[0] in _yerel_ipler()
    dosya = os.path.join(os.environ.get("TEMP") or os.environ.get("TMP") or ".", "muzik_poz.txt")
    t0 = time.time()
    osc_hazirla(baglanti, dinle_port)
    baglanti.komut(poz_oku_lua(preset, fidler, osc_satir, osc_dene=not yerel))
    satirlar, bitis = [], time.monotonic() + sure
    try:
        while time.monotonic() < bitis:
            try:
                p, _ = s.recvfrom(65535)
                adres, args = osc_coz(p)
                a = adres.rsplit("/", 1)[-1]
                satirlar.append((a, str(args[0]) if args else ""))
                if a == "son":
                    break
                continue
            except socket.timeout:
                pass
            except Exception:
                continue
            try:
                if os.path.getmtime(dosya) >= t0 - 1:
                    time.sleep(0.2)
                    with open(dosya, encoding="utf-8", errors="replace") as f:
                        satirlar = [tuple(x.partition("|")[::2]) for x in f.read().splitlines()]
                    break
            except OSError:
                pass
    finally:
        s.close()
    return poz_coz(satirlar)


def poz_coz(satirlar):
    out, son = {}, None
    for a, v in satirlar:
        if a == "v":
            f, p, t = (v.split(";") + ["", ""])[:3]
            try:
                out[f.strip()] = [round(float(p), 3), round(float(t), 3)]
            except ValueError:
                pass
        elif a == "son":
            son = v
    if son is None and not out:
        return {}, "Konsoldan cevap gelmedi (OSC geri bilgi ayarı: Ayarlar > grandMA3 canlı bağlantı)."
    if son and son.startswith("hata"):
        return out, "Konsolda hata: " + son[5:]
    if not out:
        return {}, "Preset'te bu fikstürlerin Pan / Tilt değeri yok."
    return out, ""


def seq_cue_coz(satirlar):
    q, cueler, son = None, [], None
    for a, v in satirlar:
        if a == "q":
            n, _, ad = v.partition(";")
            q = {"no": n.strip(), "ad": ad.strip()}
        elif a == "c":
            n, _, ad = v.partition(";")
            try:
                cueler.append([float(n), ad.strip()])
            except ValueError:
                pass
        elif a == "son":
            son = v
    if son is None:
        return None, "Konsoldan cevap gelmedi (OSC geri bilgi ayarı: Ayarlar > grandMA3 canlı bağlantı)."
    if son == "yok" or q is None:
        return None, "Bu sequence konsolda bulunamadı."
    if son.startswith("hata"):
        return None, "Konsolda hata: " + son[5:]
    bol = 1000.0 if cueler and max(c[0] for c in cueler) >= 1000 else 1.0  # MA3 Lua cue no bazen binde bir birimle gelir
    for c in cueler:
        v = round(c[0] / bol, 3)
        c[0] = int(v) if v == int(v) else v
    q["cueler"] = [{"no": n, "ad": ad} for n, ad in sorted(cueler, key=lambda c: c[0])]
    return q, ""


def layout_oku_lua(osc_satir=2, osc_dene=True):
    """Layout havuzu: her elemanın fikstürü (FID), yeri ve boyu. Ayrı Lua satırı (rig okuma satırı MA3'ün ~2000 karakter sınırına yakın)."""
    return _lua(
        "local Q=string.char(34) "
        "local function T(s) return (tostring(s or ''):gsub('[,;|%c]',' '):gsub(Q,'')) end "
        f"local B={{}} local OK={'true' if osc_dene else 'false'} "
        f"local function S(a,v) B[#B+1]=a..'|'..v if OK then local r=Cmd('SendOSC '..(MZO or {int(osc_satir)})..' '..Q..'/muzik/'..a..',s,'..v..Q) "
        "if tostring(r):lower():find('illegal') then OK=false end end end "
        "local function P(f) local ok,r=pcall(f) if ok then return r end return nil end local function F(o,a) return P(function() return o[a] end) end local function N(o) return F(o,'no') or F(o,'index') end "
        # layoutlar: her elemanın fikstürü (FID) ve yeri / boyu (efekt önizlemesi sahnedeki yerleşimle çizilsin)
        # her layout kendi pcall'ında (birinde hata olursa sonrakiler düşmesin); hücre elemanlarında FID yoksa MZF (üst FID + sıra)
        "pcall(function() local m=0 for _,ly in ipairs(DataPool().Layouts:Children()) do m=m+1 if m>40 then break end pcall(function() "
        "local lno=N(ly) if lno then S('l',lno..';'..T(ly.name)) local k=0 "
        "for _,el in ipairs(ly:Children()) do k=k+1 if k>2000 then break end pcall(function() "
        "local o=F(el,'object') or P(function() return el:Get('Object') end) "
        "local fid=o and (F(o,'fid') or P(function() return o:Get('FID') end)) or nil if o and MZF then fid=MZF(o,fid) end "
        "local function V(a,b) return tonumber(F(el,a) or P(function() return el:Get(b) end)) or 0 end "
        "if fid and tostring(fid)~='' and tostring(fid)~='None' then S('e',lno..';'..T(fid)..';'..V('posx','PosX')..';'..V('posy','PosY')..';'..V('positionw','PositionW')..';'..V('positionh','PositionH')) end "
        "end) end end end) end end) "
        "pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_lay.txt','w') f:write(table.concat(B,string.char(10))) f:close() end)")


def patch_oku_lua(osc_satir=2, osc_dene=True, en_cok=3000):
    """Bütün patch (group'ta olmayanlar dahil): her fikstür ve hücre. Mesaj x|fid;ad;tip;mod;adres;posx;posy;posz;rotx;roty;rotz;ust_fid;stage
    Dosya: %TEMP%/muzik_patch.txt (onPC aynı bilgisayardaysa)."""
    return _lua(
        "local Q=string.char(34) "
        "local function T(s) return (tostring(s or ''):gsub('[,;|%c]',' '):gsub(Q,'')) end "
        f"local B={{}} local OK={'true' if osc_dene else 'false'} "
        f"local function S(a,v) B[#B+1]=a..'|'..v if OK then local r=Cmd('SendOSC '..(MZO or {int(osc_satir)})..' '..Q..'/muzik/'..a..',s,'..v..Q) "
        "if tostring(r):lower():find('illegal') then OK=false end end end "
        "local function P(f) local ok,r=pcall(f) if ok then return r end return nil end "
        "local function G(o,a) return P(function() local t=o:Get(a) if type(t)=='userdata' then return t.name end return t end) end "
        "local function V(o,a) return tonumber(G(o,a)) or 0 end local n=0 "
        "local function gez(o,ust,st) for _,f in ipairs(P(function() return o:Children() end) or {}) do "
        f"n=n+1 if n>{int(en_cok)} then return end "
        "local fid=P(function() return f.fid end) or G(f,'FID') or '' if MZF then fid=MZF(f,fid) end "
        "S('x',T(fid)..';'..T(f.name)..';'..T(G(f,'FixtureType'))..';'..T(G(f,'Mode'))..';'..T(G(f,'Patch'))..';'"
        "..V(f,'PosX')..';'..V(f,'PosY')..';'..V(f,'PosZ')..';'..V(f,'RotX')..';'..V(f,'RotY')..';'..V(f,'RotZ')..';'..T(ust)..';'..T(st)) "
        "gez(f,fid,st) end end "
        "pcall(function() for _,st in ipairs(Patch().Stages:Children()) do local fx=P(function() return st.Fixtures end) "
        "if fx then gez(fx,'',st.name) end end end) S('xson',n) "
        "pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_patch.txt','w') f:write(table.concat(B,string.char(10))) f:close() end)")


def patch_coz(satirlar):
    """patch_oku_lua mesajları ('fid;ad;...' satırları) -> [{fid, ad, tip, mod, adres, konum [x,y,z] m, don [rx,ry,rz], ust, stage}]."""
    out = []
    for v in satirlar:
        p = (str(v).split(";") + [""] * 13)[:13]
        try:
            pos = [float(p[5] or 0), float(p[6] or 0), float(p[7] or 0)]
            rot = [float(p[8] or 0), float(p[9] or 0), float(p[10] or 0)]
        except ValueError:
            continue
        out.append({"fid": p[0].strip(), "ad": p[1].strip(), "tip": p[2].strip(), "mod": p[3].strip(), "adres": p[4].strip(),
                    "konum": pos, "don": rot, "ust": p[11].strip(), "stage": p[12].strip()})
    return out


def patch_oku(baglanti, dinle_port, osc_satir=2, sure=10.0):
    """Bütün patch'i okur. Dönüş (liste, hata)."""
    import os
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("0.0.0.0", int(dinle_port)))
    except OSError as e:
        return [], f"{dinle_port} portu dinlenemedi: {e}"
    s.settimeout(0.5)
    yerel = baglanti.hedef[0] in ("127.0.0.1", "localhost", "::1") or baglanti.hedef[0] in _yerel_ipler()
    osc_hazirla(baglanti, dinle_port)
    baglanti.komut(hucre_fid_lua())
    time.sleep(0.05)
    t0 = time.time()
    baglanti.komut(patch_oku_lua(osc_satir, osc_dene=not yerel))
    dosya = os.path.join(os.environ.get("TEMP") or os.environ.get("TMP") or ".", "muzik_patch.txt")
    sat, bitti, bitis = [], False, time.monotonic() + sure
    while time.monotonic() < bitis and not bitti:
        try:
            p, _ = s.recvfrom(65535)
            adres, args = osc_coz(p)
            v = str(args[0]) if args else ""
            if adres.endswith("/muzik/x"):
                sat.append(v)
                bitis = max(bitis, time.monotonic() + 2)
            elif adres.endswith("/muzik/xson"):
                bitti = True
        except socket.timeout:
            try:
                if os.path.getmtime(dosya) >= t0 - 1:
                    time.sleep(0.3)
                    with open(dosya, encoding="utf-8", errors="replace") as f:
                        sat = [ln.partition("|")[2] for ln in f.read().splitlines() if ln.startswith("x|")]
                    bitti = True
            except OSError:
                pass
        except Exception:
            continue
    s.close()
    out = patch_coz(sat)
    return out, ("" if out else "Konsoldan patch gelmedi (OSC ayarlarına bak: Send ve Send Command açık mı)")


# Fikstür tipleri: her tipin hangi özellikleri var (Dimmer, Pan/Tilt, RGB, Zoom, Shutter ...), kaç hücresi (alt fikstür)
# var, modu ne. Gruplardaki fikstürler seçilip GetUIChannelIndex ile denenir. Mesaj: /muzik/t "tip;Ozellik+Ozellik;hucre;mod"
TIP_OZ = ("Dimmer", "Pan", "Tilt", "ColorRGB_R", "ColorRGB_C", "ColorAdd_R", "ColorAdd_W", "CTO", "Color1", "Gobo1", "Zoom",
          "Focus1", "Shutter1", "Prism1", "Frost1", "Iris", "Effect1",
          # kinetik (winch) cihazlar: yükseklik, hız, kontrol ve tüm RGB kanalları (OrbisFly: TARGETHEIGHT, PositionMSpeed, RESET)
          "ColorRGB_G", "ColorRGB_B", "TARGETHEIGHT", "PositionMSpeed", "XYZ_Z", "Position_Z", "Winch", "Height", "RESET", "Control")


def tip_oku_lua(osc_satir=2, en_cok=60, osc_dene=True):
    """İki Lua satırı (MA3 ~1830 karakterden uzun satırı keser): 1. yardımcıları MZT tablosuna koyar, 2. okur ve yollar."""
    l1 = _lua(
        "MZT={} local M=MZT local Q=string.char(34) M.Q=Q "
        "function M.T(s) return (tostring(s or ''):gsub('[,;|+%c]',' '):gsub(Q,'')) end "
        f"M.B={{}} M.OK={'true' if osc_dene else 'false'} "
        f"function M.S(a,v) M.B[#M.B+1]=a..'|'..v if M.OK then local r=Cmd('SendOSC '..(MZO or {int(osc_satir)})..' '..Q..'/muzik/'..a..',s,'..v..Q) "
        "if tostring(r):lower():find('illegal') then M.OK=false end end end "
        "function M.P(f) local ok,r=pcall(f) if ok then return r end return nil end local P=M.P "
        "function M.N(o) return P(function() return o.no end) or P(function() return o.index end) end "
        "function M.A(o,a) return P(function() local t=o:Get(a) return type(t)=='string' and t or t.name end) or '' end "
        "M.AI={} for _,a in ipairs({" + ",".join(f"'{a}'" for a in TIP_OZ) + "}) do M.AI[a]=P(function() return GetAttributeIndex(a) end) end "
        # Z: bu seçim sırasındaki (alt) fikstürde hangi özellikler var. Hücreli cihazda ana fikstürün (master dimmer /
        # shutter) özellikleri ayrı tutulur (y.p): pixel efekti çalışsın diye ana cihazın master'ı açık olmalı
        # sedat 5.12: SFX / yeni cihazlar: bilinen liste dışındaki özellikler de (show'daki bütün attribute tanımları)
        "pcall(function() for _,a in ipairs(ShowData().LivePatch.AttributeDefinitions.Attributes:Children()) do local nm=a.name "
        "if nm and M.AI[nm]==nil then M.AI[nm]=P(function() return GetAttributeIndex(nm) end) end end end) "
        "function M.Z(i,t) for a,ix in pairs(M.AI) do if ix and P(function() return GetUIChannelIndex(i,ix) end) then t[a]=1 end end end "
        "function M.C(h) return P(function() return #h:Children() end) or 0 end "
        "function M.L(t) local r={} for a in pairs(t) do r[#r+1]=a end return table.concat(r,'+') end")
    l2 = _lua(
        "local M=MZT local S,T,P,N,A,Z,C=M.S,M.T,M.P,M.N,M.A,M.Z,M.C "
        "M.Y={} local Y=M.Y local n=0 pcall(function() "
        f"for _,g in ipairs(DataPool().Groups:Children()) do n=n+1 if n>{int(en_cok)} then break end local no=N(g) "
        "if no then Cmd('ClearSelection') Cmd('Group '..no) local i=SelectionFirst() local k=0 "
        "while i and k<500 do k=k+1 local h=GetSubfixture(i) local tp=A(h,'FixtureType') local y=Y[tp] "
        "if not y then y={a={},p={},c=0,m=A(h,'Mode'),n=0} Y[tp]=y end "
        "if y.n<12 then y.n=y.n+1 local c=C(h) Z(i,c>0 and y.p or y.a) if c>y.c then y.c=c end "
        "y.f=y.f or tostring(P(function() return h.fid end) or ''):match('^(%d+)%.') end "
        "i=SelectionNext(i) end end end "
        # grupta yalnız hücreler varsa ana fikstür ayrıca seçilip denenir
        "for _,y in pairs(Y) do if y.f and not next(y.p) then Cmd('ClearSelection') Cmd('Fixture '..y.f) local j=SelectionFirst() "
        "while j do local h=GetSubfixture(j) if C(h)>0 then Z(j,y.p) if y.c<C(h) then y.c=C(h) end break end j=SelectionNext(j) end end end end) Cmd('ClearSelection') "
        "for t,y in pairs(Y) do S('t',T(t)..';'..M.L(y.a)..';'..y.c..';'..T(y.m)..';'..M.L(y.p)) end "
        "pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_tip.txt','w') f:write(table.concat(M.B,string.char(10))) f:close() end)")
    # 3. cihazın iç yapısı: her tipten bir cihaz (ana + hücreler, 'Fixture 301.' ile) -> hücre adı ve kendi özellikleri
    # (ortada strobe, iki şerit pixel, arkada RGB plate gibi). Mesaj: h|tip;fid;ad;özellik+özellik
    l3 = _lua(
        "local M=MZT local S,T,P,A,Z=M.S,M.T,M.P,M.A,M.Z pcall(function() "
        "for tp,y in pairs(M.Y or {}) do if y.f then Cmd('ClearSelection') Cmd('Fixture '..y.f..'.') local i=SelectionFirst() local k=0 "
        "while i and k<200 do k=k+1 local h=GetSubfixture(i) local t={} Z(i,t) "
        "local fid=P(function() return h.fid end) or '' if MZF then fid=MZF(h,fid) end "
        "S('h',T(tp)..';'..T(fid)..';'..T(P(function() return h.name end))..';'..M.L(t)) i=SelectionNext(i) end end end end) Cmd('ClearSelection') "
        "pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_tip.txt','w') f:write(table.concat(M.B,string.char(10))) f:close() end)")
    # 4. group'ta olmayan tipler (sedat 5.12: MA3'te daha fazla fixture type var, exe göstermiyordu): patch'ten her tipin
    # ilk fikstürü seçilip özellikleri denenir
    l4 = _lua(
        "local M=MZT local S,T,P,A,Z=M.S,M.T,M.P,M.A,M.Z M.Y=M.Y or {} local G={} local n=0 pcall(function() "
        "local function gez(o) for _,f in ipairs(P(function() return o:Children() end) or {}) do n=n+1 if n>5000 then return end "
        "local tp=A(f,'FixtureType') if tp~='' and not M.Y[tp] and G[tp]==nil then G[tp]=P(function() return f.fid end) or false end end end "
        "for _,st in ipairs(Patch().Stages:Children()) do local fx=P(function() return st.Fixtures end) if fx then gez(fx) end end "
        "for tp,fid in pairs(G) do if fid then Cmd('ClearSelection') Cmd('Fixture '..fid) local i=SelectionFirst() if i then "
        "local y={a={},p={},c=0,n=1} y.m=A(GetSubfixture(i),'Mode') Z(i,y.a) M.Y[tp]=y S('t',T(tp)..';'..M.L(y.a)..';0;'..T(y.m)..';') end end end "
        "end) Cmd('ClearSelection') "
        "pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_tip.txt','w') f:write(table.concat(M.B,string.char(10))) f:close() end)")
    return [l1, l2, l3, l4]


def rig_tamamla(gruplar, tipler):
    """Grupların özellik / yetenek / rol / cihaz / master bilgisi (konsoldan da MVR'den de okunan gruplar için)."""
    out = []
    for g in gruplar:
        tl = sorted({f["tip"] for f in g["fikstur"]})
        oz = sorted({o for t in tl for o in (tipler.get(t) or {}).get("ozellik", [])})
        g["ozellik"], g["yetenek"] = oz, yetenek(oz)
        g["hucre"] = max([(tipler.get(t) or {}).get("hucre", 0) for t in tl] or [0])
        g["rol"] = rol_tahmin(g["ad"], tl, oz)
        if tl:  # en çok fikstürü olan tipe göre cihaz
            ana_tip = max(tl, key=lambda t: sum(1 for f in g["fikstur"] if f["tip"] == t))
            g["cihaz"] = cihaz_tani(ana_tip, tipler.get(ana_tip))
            g["rol"] = cihaz_rol(g["ad"], tl, ana_tip, g["cihaz"], g["rol"])
        g["grid_oneri"] = grid_oneri(g, tipler)
        g["master"] = master_durum(g, tipler)
        if g["master"]:
            g["master"]["hucre_oz"] = sorted({o for t in tl for o in (tipler.get(t) or {}).get("hucre_oz", [])})
        dm = [f.get("dimmer") for f in g["fikstur"]]
        g["dimmersiz"] = bool(dm) and all(x is False for x in dm)  # hepsi sade RGB: parlaklık renge işlenir
        out.append(g)
    return out


def tip_coz(v):
    """'/muzik/t' satırı -> (tip, {ozellik: [...], hucre, mod})."""
    p = (v.split(";") + [""] * 5)[:5]
    ana = sorted(x for x in p[4].split("+") if x.strip())  # hücreli cihazın ana fikstüründeki (master) özellikler
    hucre_oz = sorted(x for x in p[1].split("+") if x.strip())
    oz = sorted(set(hucre_oz) | set(ana))
    try:
        hc = int(float(p[2] or 0))
    except ValueError:
        hc = 0
    return p[0].strip(), {"ozellik": oz, "hucre": hc, "mod": p[3].strip(), "hucre_oz": hucre_oz, "ana_oz": ana}


def master_durum(g, tipler):
    """Hücreli cihazda pixel efekti çalışsın diye ana fikstürün master'ı: hücrelerde Dimmer yok, anada Dimmer / Shutter varsa
    ana fikstürlerin master Dimmer'ı Full, Shutter'ı Open olmalı. Dönüş None ya da {dimmer, shutter, ana_fidler, yazi}."""
    fx = [f for f in g.get("fikstur") or [] if str(f.get("fid") or "").strip()]
    ana_fid, dm, sh = set(), False, False
    for f in fx:
        b = tipler.get(f.get("tip")) or {}
        ana, hc = set(b.get("ana_oz") or []), set(b.get("hucre_oz") or [])
        if int(b.get("hucre") or 0) <= 1 or not ana & {"Dimmer", "Shutter1"}:
            continue
        ana_fid.add(str(f["fid"]).split(".")[0])
        dm = dm or ("Dimmer" in ana and "Dimmer" not in hc)
        sh = sh or ("Shutter1" in ana and "Shutter1" not in hc)
    if not ana_fid or not (dm or sh):
        return None
    ne = " ve ".join(x for x, v in (("master Dimmer", dm), ("Shutter", sh)) if v)
    return {"dimmer": dm, "shutter": sh, "ana_fidler": sorted(ana_fid, key=lambda x: _fid_say(x)),
            "yazi": f"Hücrelerin kendi {'dimmer' if dm else 'shutter'}'ı yok: {ne} ana cihazda. Ana cihaz kapalıysa pixel efekti görünmez"}


def cihaz_yapi(b):
    """Cihazın iç yapısı (MA3 fixture tipinden okunan hücreler): parçalar adlarına göre toplanır.
    Dönüş [{ad, adet, oz, gorev, fidler}] ve kısa yazı ('Ana: Pan/Tilt, Dimmer · Pixel ×24 RGB · Strobe ×1')."""
    hl = (b or {}).get("hucreler") or []
    if not hl:
        return [], ""
    parca = {}
    for i, h in enumerate(hl):
        ana = "." not in str(h.get("fid") or "") and i == 0
        ad = "Ana" if ana else (re.sub(r"[\s_\-]*\d+$", "", str(h.get("ad") or "").strip()) or "Hücre")
        p = parca.setdefault(ad, {"ad": ad, "adet": 0, "oz": set(), "fidler": []})
        p["adet"] += 1
        p["oz"] |= set(h.get("oz") or [])
        p["fidler"].append(h.get("fid"))
    out = []
    for p in parca.values():
        o = p["oz"]
        renk = bool(o & {"ColorRGB_R", "ColorAdd_R", "ColorRGB_C"})
        g = ("gövde" if o & {"Pan", "Tilt"} else "pixel" if renk and p["adet"] > 1 else "renk" if renk
             else "strobe" if o & {"Shutter1", "Dimmer"} and p["ad"] != "Ana" else "ana" if p["ad"] == "Ana" else "diğer")
        out.append(dict(p, oz=sorted(o), gorev=g))
    yazi = " · ".join(f"{p['ad']}" + (f" ×{p['adet']}" if p["adet"] > 1 else "") + (f" ({', '.join(yetenek(p['oz']))})" if yetenek(p["oz"]) else "")
                      for p in out)
    return out, yazi


def yetenek(oz):
    """Özellik listesinden kısa yetenek etiketleri (ekranda gösterilir)."""
    o = set(oz or [])
    out = []
    if "Pan" in o or "Tilt" in o:
        out.append("Pan/Tilt" if {"Pan", "Tilt"} <= o else ("Pan" if "Pan" in o else "Tilt"))
    if "Dimmer" in o:
        out.append("Dimmer")
    if o & {"ColorRGB_R", "ColorAdd_R"}:
        out.append("RGB" + ("W" if "ColorAdd_W" in o else ""))
    elif "ColorRGB_C" in o:
        out.append("CMY")
    if "Color1" in o:
        out.append("Renk teker")
    for a, ad in (("CTO", "CTO"), ("Gobo1", "Gobo"), ("Zoom", "Zoom"), ("Focus1", "Focus"), ("Shutter1", "Strobe"), ("Prism1", "Prizma"),
                  ("Frost1", "Frost"), ("Iris", "Iris"), ("Effect1", "Efekt")):
        if a in o:
            out.append(ad)
    return out

SON_TIP = {}


# ---------------- Cihaz tanıma (tipe göre efekt) ----------------
# Fikstür tipi adından bilinen cihazlar; bilinmeyenler konsoldan okunan özelliklerden (aile) tanınır.
# aile: kafa_tilt (hücre başına tilt), kafa_tilt_zoom, kafa_pantilt (hücre başına pan/tilt), pixel_bar, hucre_strobe,
#       hareketli (tek kafa pan/tilt), wash, strobe, diger
CIHAZLAR = (
    (("volero",), {"ad": "Claypaky Volero Wave", "aile": "kafa_tilt", "hucre": 8,
                   "not": "8 ayna, her birinin tilti ayrı; renk / dimmer ortak (pixel modunda 8 piksel)"}),
    (("fusion 8fx", "fusion8fx", "8fx"), {"ad": "SSP Fusion 8FX", "aile": "kafa_tilt", "hucre": 8, "sonsuz": True,
                                          "not": "8 RGBW kafa, sonsuz tilt, kafada şerit efekti"}),
    (("pxl curve", "pxlcurve"), {"ad": "Chauvet COLORado PXL Curve", "aile": "kafa_tilt_zoom", "hucre": 12,
                                 "not": "12 hücre: her birinde tilt, zoom, dimmer, RGBW"}),
    (("pxl bar", "pxlbar"), {"ad": "Chauvet COLORado PXL Bar", "aile": "pixel_bar", "hucre": 16,
                             "not": "16 RGBW hücre, bütün bar tek tilt, 2 zoom bölgesi"}),
    (("tornado",), {"ad": "Acme Tornado", "aile": "kafa_pantilt", "hucre": 5,
                    "not": "5 kafa: her birinde pan / tilt, RGBL, zoom ve 8 bloklu LED halka"}),
    (("gemini",), {"ad": "Acme Gemini", "aile": "hucre_strobe", "hucre": 5,
                   "not": "ön yüz 5 RGBW hücre + zoom, arka yüz 18 bölgeli beyaz strobe"}),
    (("dotline", "tb 1060", "tb1060"), {"ad": "Acme Super Dotline", "aile": "pixel_bar", "hucre": 10,
                   "not": "1 m bar: 10 RGBW ana hücre (zoom 2.8-31°) + arka şerit 12 bölge CW/WW + RGB, bütün bar tek tilt 202°"}),
    (("strike m", "strikem", "color strike"), {"ad": "Chauvet Color STRIKE M", "aile": "strike", "hucre": 14,
                   "not": "14 RGB plate piksel + 2 beyaz tüpte 28 beam piksel, motorlu tilt 180°"
                          " (74CH: plate RGB ch5-46, beam ch47-74)"}),
)

AILE_AD = {"kafa_tilt": "Çok kafalı tilt", "kafa_tilt_zoom": "Çok kafalı tilt + zoom", "kafa_pantilt": "Çok kafalı pan / tilt",
           "pixel_bar": "Pixel bar", "hucre_strobe": "Hücre + strobe", "hareketli": "Hareketli kafa", "wash": "Wash / par",
           "strobe": "Strobe", "strike": "Strike (RGB plate + beyaz beam)", "diger": "Diğer"}

# aileler kategoriye: Pixel line, Wave (çok kafalı), Strike (strobe), Hareketli, Wash, Diğer
KATEGORI = {"pixel_bar": "Pixel line", "kafa_tilt": "Wave", "kafa_tilt_zoom": "Wave", "kafa_pantilt": "Wave",
            "hucre_strobe": "Strike", "strike": "Strike", "strobe": "Strike", "hareketli": "Hareketli", "wash": "Wash",
            "diger": "Diğer"}

# aileye göre önerilen efekt türleri (düzenleyicide "Bu cihaza uygun" diye öne çıkar)
AILE_ONERI = {
    "kafa_tilt": ["Tilt dalgası (hücreler)", "Step flyout (hücreler)", "Comet / bounce (renk)", "Magic color"],
    "kafa_tilt_zoom": ["Tilt dalgası (hücreler)", "Zoom dalgası", "Comet / bounce", "Magic color"],
    "kafa_pantilt": ["Fan / align (kafalar)", "Step flyout (kafalar)", "Halka comet", "Renk chase"],
    "pixel_bar": ["Comet", "Bounce / VU", "Dolup boşalma", "Magic color"],
    "hucre_strobe": ["Renk chase (hücreler)", "Strobe bölge chase", "Bounce / VU (strobe)"],
    "hareketli": ["Fan / align", "Step flyout", "Pan / tilt dalgası"],
    "wash": ["Dimmer chase", "Renk chase", "Magic color"],
    "strobe": ["Strobe chase", "Bounce / VU"],
    "strike": ["Comet (plate)", "Dolup boşalma + strobe (beam)", "Bounce / VU", "Magic color (plate)"],
    "diger": [],
}


def cihaz_tani(tip_ad, bil=None):
    """Tip adı + okunan özellikler -> {ad, aile, aile_ad, hucre, not, oneri}."""
    a = (tip_ad or "").lower()
    bil = bil or {}
    oz = set(bil.get("ozellik") or [])
    hc = int(bil.get("hucre") or 0)
    for anahtar, pr in CIHAZLAR:
        if any(x in a for x in anahtar):
            d = dict(pr)
            d["hucre"] = hc if hc > 1 else d["hucre"]
            break
    else:
        renk = bool(oz & {"ColorRGB_R", "ColorAdd_R", "ColorRGB_C"})
        if hc > 1 and {"Pan", "Tilt"} <= oz:
            aile = "kafa_pantilt"
        elif hc > 1 and "Tilt" in oz:
            aile = "kafa_tilt_zoom" if "Zoom" in oz else "kafa_tilt"
        elif hc > 1:
            aile = "hucre_strobe" if "Shutter1" in oz and not renk else "pixel_bar"
        elif {"Pan", "Tilt"} <= oz:
            aile = "hareketli"
        elif renk:
            aile = "wash"
        elif "Shutter1" in oz:
            aile = "strobe"
        else:
            aile = "diger"
        d = {"ad": tip_ad or "", "aile": aile, "hucre": hc, "not": ""}
    d["aile_ad"] = AILE_AD.get(d["aile"], d["aile"])
    d["kategori"] = KATEGORI.get(d["aile"], "Diğer")
    d["oneri"] = AILE_ONERI.get(d["aile"], [])
    if bil.get("mod"):
        d["mod"] = bil["mod"]
    return d


def cihaz_rol(grup_ad, tipler, ana_tip, cihaz, rol):
    """Cihaz ailesine göre görev: pixel bar -> pixel; çok kafalı / strike efekt cihazı (Tornado, Volero, Strike M...) -> efekt
    (wash değil). Bilinen cihazda her zaman, bilinmeyende ad bir şey söylemiyorsa."""
    ail = (cihaz or {}).get("aile")
    bos = _rol_ad((grup_ad + " " + " ".join(tipler)).lower()) == "diger"
    if ail == "pixel_bar" and bos:
        return "pixel"
    if ail in ("kafa_tilt", "kafa_tilt_zoom", "kafa_pantilt", "hucre_strobe", "strike"):
        bilinen = any(any(x in (ana_tip or "").lower() for x in an) for an, _ in CIHAZLAR)
        if bilinen or bos:
            return "efekt"
    return rol


def _fid_say(f):
    a, _, b = str(f).partition(".")
    try:
        return int(a), (int(b) if b else 0)
    except ValueError:
        return 10 ** 9, 0


def grid_oneri(g, tipler):
    """Grubun hücre durumu ve grid önerisi. Dönüş {durum: tamam|ana|karisik|tek, yazi, ana_fidler, hucre, komut_sec}."""
    fx = [f for f in g.get("fikstur") or [] if str(f.get("fid") or "").strip()]
    if not fx:
        return {"durum": "tek", "yazi": ""}
    hc = max([int((tipler.get(f.get("tip")) or {}).get("hucre") or 0) for f in fx] or [0])
    alt = [f for f in fx if "." in str(f["fid"])]
    ana = sorted({str(f["fid"]).split(".")[0] for f in fx}, key=lambda x: _fid_say(x))
    xs, ys = {f["x"] for f in fx}, {f["y"] for f in fx}
    if hc <= 1:
        return {"durum": "tek", "yazi": f"Grid {len(xs)}×{len(ys)}"}
    if not alt:
        sec = " + ".join(f"{a}.1 Thru {a}.{hc}" for a in ana)
        return {"durum": "ana", "hucre": hc, "ana_fidler": ana, "komut_sec": sec,
                "yazi": f"Grupta ana cihazlar var ({len(ana)} adet), hücreler yok. Hücre efekti için {len(ana)}×{hc} = {len(ana) * hc} hücrelik "
                        f"grup önerilir: grid {len(ana) * hc}×1 (cihazlar yan yana, hücreler soldan sağa)"}
    sira = sorted(fx, key=lambda f: (f.get("y", 0), f.get("x", 0)))
    dogru = [_fid_say(f["fid"]) for f in sira] == sorted(_fid_say(f["fid"]) for f in fx)
    if dogru:
        return {"durum": "tamam", "hucre": hc, "yazi": f"Hücre grubu, grid {len(xs)}×{len(ys)}: sıra doğru"}
    sec = " + ".join(f"{a}.1 Thru {a}.{hc}" for a in ana)
    return {"durum": "karisik", "hucre": hc, "ana_fidler": ana, "komut_sec": sec,
            "yazi": f"Hücrelerin grid sırası fixture sırasıyla aynı değil. Öneri: grid {len(ana) * hc}×1 (cihazlar yan yana)"}


def master_default_komutlari(ana_fidler, grup_no=None, hucre_oz=(), renk_sifir=True):
    """Pixel efekti için kalıcı ayar (MA3 Store Default): ana cihazların master Dimmer'ı 100 olur; hücrelerin rengi 0
    (yoksa varsayılan beyaz olduğu için master açılınca hücreler hep yanar). Geri almak: aynı seçimle Store Default /Remove."""
    fid = " + ".join(str(int(f)) for f in ana_fidler if str(f).isdigit())
    if not fid:
        return []
    kl = ["ClearAll", f"Fixture {fid}", 'Attribute "Dimmer" At 100']
    oz = set(hucre_oz or [])
    if renk_sifir and grup_no and oz & {"ColorRGB_R", "ColorAdd_R"}:
        kl += ["ClearSelection", f"Group {int(grup_no)}"]
        if "ColorRGB_R" in oz:
            kl += [f'Attribute "ColorRGB_{c}" At 0' for c in "RGB"]
        if "ColorAdd_R" in oz:
            kl += [f'Attribute "ColorAdd_{c}" At 0' for c in "RGB"] + (['Attribute "ColorAdd_W" At 0'] if "ColorAdd_W" in oz else [])
    if len(kl) > 3:  # Store Default seçime bakabilir (Use Selection): ana cihazlar + hücreler birlikte seçili olsun
        kl.append(f"Fixture {fid} + Group {int(grup_no)}")
    return kl + ["Store Default /Merge", "ClearAll"]


def hucre_grup_komutlari(sec, no, ad):
    """Hücre grubunu konsolda boş bir gruba yazar (seçim sırası = grid: tek satır, soldan sağa)."""
    ad = str(ad).replace('"', "")[:40] or "Hucreler"
    return ["ClearAll", f"Fixture {sec}", f"Store Group {int(no)}", f'Label Group {int(no)} "{ad}"', "ClearAll"]


ROLLER = ("wash", "spot", "beam", "strobe", "pixel", "blinder", "diger")


def rol_tahmin(grup_ad, tipler, ozellik=None):
    """Grup adı + fikstür tipi adlarından görev tahmini. Ad bir şey söylemiyorsa konsoldan okunan özelliklere bakılır."""
    a = (grup_ad + " " + " ".join(tipler)).lower()
    r = _rol_ad(a)
    if r != "diger" or not ozellik:
        return r
    o = set(ozellik)
    if {"Pan", "Tilt"} <= o:
        return "spot" if o & {"Gobo1", "Iris", "Focus1"} else "wash"
    if o & {"ColorRGB_R", "ColorAdd_R"}:
        return "wash"
    if "Shutter1" in o and not o & {"ColorRGB_R", "ColorAdd_R", "ColorRGB_C"}:
        return "strobe"
    return r


def _rol_ad(a):

    def var(*k):
        return any(x in a for x in k)
    if var("strobe", "atomic", "jdc", "x4 bar", "sunstrip"):
        return "strobe"
    if var("blinder", "molefay", "dwe", "mole"):
        return "blinder"
    if var("pixel", "batten", "strip", "matrix", "tube", "bar", "led bar", "pixbar"):
        return "pixel"
    if var("beam", "sharpy", "hybrid", "mythos", "pointe", "b-eye", "beye"):
        return "beam"
    if var("spot", "profile", "prof", "bmfl", "viper", "mega pointe"):
        return "spot"
    if var("wash", "par", "aura", "flood", "cyc", "led", "zoom"):
        return "wash"
    return "diger"


def _yerel_ipler():
    try:
        return {i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None)}
    except OSError:
        return set()


SON_LAYOUT = []  # son okumada gelen layoutlar [{no, ad, eleman: [{fid, x, y, w, h}]}]


def rig_oku(baglanti, dinle_port, osc_satir=2, sure=6.0):
    """Komutu yollar, cevapları bekler. Dönüş: gruplar [{no, ad, rol, fikstur: [{sira, x, y, z, fid, tip, ad}]}], hata,
    presetler [{havuz (1 dimmer, 2 position, 3 gobo, 4 renk, 5 beam), no, ad}]."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("0.0.0.0", int(dinle_port)))
    except OSError as e:
        return [], f"{dinle_port} portu dinlenemedi: {e}", []
    try:  # büyük layoutlarda (640 piksel) yüzlerce mesaj art arda gelir: tampon taşmasın
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
    except OSError:
        pass
    s.settimeout(0.5)
    # konsol bu bilgisayardaysa (onPC) geri bilgi dosyadan okunur, SendOSC hiç denenmez (bazı kurulumlar
    # "Illegal property: SendOSC" diye kırmızı satır basıyordu). Uzak konsolda OSC denenir.
    yerel = baglanti.hedef[0] in ("127.0.0.1", "localhost", "::1") or baglanti.hedef[0] in _yerel_ipler()
    osc_hazirla(baglanti, dinle_port)
    baglanti.komut(hucre_fid_lua())  # MZF: layout'taki hücre elemanları da FID bulsun
    baglanti.komut(layout_oku_lua(osc_satir, osc_dene=not yerel))  # önce layoutlar (mesajları rig'in 'son'undan önce gelir)
    for k_ in tip_oku_lua(osc_satir, osc_dene=not yerel):  # fikstür tipleri (özellik / hücre / mod / ana master)
        baglanti.komut(k_)
    time.sleep(0.05)
    baglanti.komut(rig_oku_lua(osc_satir, osc_dene=not yerel))
    import os
    dosya = os.path.join(os.environ.get("TEMP") or os.environ.get("TMP") or ".", "muzik_rig.txt")
    t0 = time.time()
    gruplar, son, bitis, presetler, layoutlar = {}, None, time.monotonic() + sure, [], {}
    tipler = {}

    def mesajlar():
        nonlocal bitis
        while time.monotonic() < bitis:
            try:
                p, _ = s.recvfrom(65535)
            except socket.timeout:
                # SendOSC çalışmıyorsa konsol (aynı bilgisayardaki onPC) sonucu dosyaya yazar
                try:
                    if os.path.getmtime(dosya) >= t0 - 1:
                        time.sleep(0.3)
                        for ad_ in ("muzik_lay.txt", "muzik_tip.txt"):
                            try:
                                ld = os.path.join(os.path.dirname(dosya), ad_)
                                if os.path.getmtime(ld) >= t0 - 1:
                                    with open(ld, encoding="utf-8", errors="replace") as f:
                                        for ln in f.read().splitlines():
                                            a, _, v = ln.partition("|")
                                            yield "/muzik/" + a, v
                            except OSError:
                                pass
                        with open(dosya, encoding="utf-8", errors="replace") as f:
                            for ln in f.read().splitlines():
                                a, _, v = ln.partition("|")
                                yield "/muzik/" + a, v
                        return
                except OSError:
                    pass
                continue
            try:
                adres, args = osc_coz(p)
            except Exception:
                continue
            yield adres, (str(args[0]) if args else "")

    for adres, v in mesajlar():
        if adres.endswith("/muzik/g"):
            no, _, ad = v.partition(";")
            gruplar[no] = {"no": no, "ad": ad.strip(), "fikstur": []}
            bitis = max(bitis, time.monotonic() + 2)
        elif adres.endswith("/muzik/f"):
            p8 = (v.split(";") + [""] * 9)[:9]
            g = gruplar.setdefault(p8[0], {"no": p8[0], "ad": p8[0], "fikstur": []})
            try:
                g["fikstur"].append({"sira": int(p8[1]), "x": int(float(p8[2])), "y": int(float(p8[3])), "z": int(float(p8[4])),
                                     "fid": p8[5].strip(), "tip": p8[6].strip(), "ad": p8[7].strip(),
                                     "dimmer": {"1": True, "0": False}.get(p8[8].strip())})
            except ValueError:
                pass
        elif adres.endswith("/muzik/p"):
            p3 = (v.split(";") + ["", "", ""])[:3]
            if p3[0].strip().isdigit() and p3[1].strip().isdigit():
                presetler.append({"havuz": int(p3[0]), "no": int(p3[1]), "ad": p3[2].strip()})
            bitis = max(bitis, time.monotonic() + 2)
        elif adres.endswith("/muzik/l"):
            no, _, ad = v.partition(";")
            layoutlar[no] = {"no": no, "ad": ad.strip(), "eleman": []}
            bitis = max(bitis, time.monotonic() + 2)
        elif adres.endswith("/muzik/e"):
            p6 = (v.split(";") + [""] * 6)[:6]
            try:
                layoutlar.setdefault(p6[0], {"no": p6[0], "ad": p6[0], "eleman": []})["eleman"].append(
                    {"fid": p6[1].strip(), "x": float(p6[2]), "y": float(p6[3]), "w": float(p6[4] or 0), "h": float(p6[5] or 0)})
            except ValueError:
                pass
            bitis = max(bitis, time.monotonic() + 2)
        elif adres.endswith("/muzik/t"):
            ad_, bil = tip_coz(v)
            if ad_:
                tipler[ad_] = dict(bil, hucreler=(tipler.get(ad_) or {}).get("hucreler") or [])
        elif adres.endswith("/muzik/h"):
            p4 = (v.split(";") + [""] * 4)[:4]
            if p4[0].strip():
                tipler.setdefault(p4[0].strip(), {"ozellik": [], "hucre": 0, "mod": "", "hucre_oz": [], "ana_oz": []}).setdefault("hucreler", []).append(
                    {"fid": p4[1].strip(), "ad": p4[2].strip(), "oz": [a for a in p4[3].split("+") if a.strip()]})
        elif adres.endswith("/muzik/son"):
            son = v
            break
    s.close()
    SON_LAYOUT[:] = [x for x in layoutlar.values() if x["eleman"]]
    SON_TIP.clear()
    SON_TIP.update({k: dict(v, yetenek=yetenek(v["ozellik"]), yapi=cihaz_yapi(v)[1]) for k, v in tipler.items()})
    out = rig_tamamla(list(gruplar.values()), tipler)
    if son is None and not out:
        return [], (f"Konsoldan cevap gelmedi. MA3 > In & Out > OSC: {osc_satir}. satırda Send ve Send Command açık mı, Enable Output açık mı, IP bu bilgisayar mı, "
                    f"port {dinle_port} mi? (Ayrıca bilgisayarın güvenlik duvarı UDP {dinle_port}'e izin vermeli.)"), []
    if son and son.startswith("hata"):
        return out, "Konsolda hata: " + son[5:], presetler
    return out, "", presetler


# ---- Show hafızası: konsolda yazılmış cue'ların içi (taşınabilir yap + eşitle) ----
# Her cue programmer'a alınır (SelFix + At Sequence s Cue c), seçimdeki her fikstürün her özelliği GetProgPhaser ile okunur:
# tek değer ya da phaser'ın bütün adımları. Mesajlar: c|seq;cue;ad;recipe_satiri  v|seq;cue;fid;ozellik;abs1/abs2/...
# Programmer temizlenir (ClearAll): okuma sırasında programmer'da iş olmamalı.
CUE_OZ = TIP_OZ + ("Gobo1_Pos", "Gobo2", "Color2", "Prism1_Pos", "Animation1", "StrobeRatio")


def cue_icerik_lua(seqler, osc_satir=2, osc_dene=True, en_cok=20000):
    """İki Lua satırı (MA3 ~1830 karakterden uzun satırı keser): 1. yardımcılar MZC tablosuna, 2. okuma."""
    sl = ",".join(str(int(s)) if str(s).strip().isdigit() else "'" + _ad_temiz(str(s)).replace("'", "") + "'"
                  for s in seqler if str(s).strip()) or "0"
    oz = ",".join(f"'{a}'" for a in dict.fromkeys(CUE_OZ))
    l1 = _lua(
        "MZC={} local M=MZC local Q=string.char(34) "
        "function M.T(s) return (tostring(s or ''):gsub('[;|/%c]',' '):gsub(Q,'')) end "
        f"M.B={{}} M.OK={'true' if osc_dene else 'false'} M.N=0 "
        f"function M.S(a,v) M.N=M.N+1 if M.N>{int(en_cok)} then return end M.B[#M.B+1]=a..'|'..v if M.OK then local r=Cmd('SendOSC '..(MZO or {int(osc_satir)})..' '..Q..'/muzik/'..a..',s,'..v..Q) "
        "if tostring(r):lower():find('illegal') then M.OK=false end end end "
        "function M.P(f) local ok,r=pcall(f) if ok then return r end return nil end "
        "function M.K(o) local ok,r=pcall(function() return o:Children() end) if ok and type(r)=='table' then return r end return {} end "
        f"M.AI={{}} for _,a in ipairs({{{oz}}}) do local ix=M.P(function() return GetAttributeIndex(a) end) if ix then M.AI[#M.AI+1]={{a,ix}} end end "
        "function M.V(s,cn) local i=SelectionFirst() while i do local sf=GetSubfixture(i) local fid=M.P(function() return sf.fid end) or '' "
        "if MZF then fid=MZF(sf,fid) end for _,a in ipairs(M.AI) do local u=M.P(function() return GetUIChannelIndex(i,a[2]) end) "
        "local r=u and M.P(function() return GetProgPhaser(u,false) end) "
        "if type(r)=='table' and r[1] then local w={} for j,st in ipairs(r) do w[j]=tostring(st.absolute or st.abs or '') end "
        "local ph=M.P(function() return r.phase or r.Phase end) local wd=M.P(function() return r.width or r.Width end) "
        "M.S('v',s..';'..cn..';'..M.T(fid)..';'..a[1]..';'..table.concat(w,'/')..';'..tostring(ph or '')..';'..tostring(wd or '')) end end i=SelectionNext(i) end end")
    l2 = _lua(
        "local M=MZC local S,T,K=M.S,M.T,M.K pcall(function() "
        f"for _,a in ipairs({{{sl}}}) do local q=nil if type(a)=='number' then q=DataPool().Sequences[a] else for _,x in ipairs(K(DataPool().Sequences)) do if tostring(x.name)==a then q=x end end end "
        "if not q then S('q','0;yok;'..T(a)) else local s=q.no S('q',s..';'..T(q.name)..';'..T(a)) "
        "local cs,bin={},false for _,x in ipairs(K(q)) do local k=tonumber(x.no) local nm=tostring(x.name or '') "
        "if k and k>0 and nm~='OffCue' and nm~='CueZero' then cs[#cs+1]=x if k>=1000 then bin=true end end end "
        "for _,x in ipairs(cs) do local cn=tonumber(x.no) if bin then cn=cn/1000 end if cn==math.floor(cn) then cn=math.floor(cn) end local rc=0 "
        "for _,p in ipairs(K(x)) do rc=rc+#K(p) end S('c',s..';'..cn..';'..T(x.name)..';'..rc) "
        "Cmd('ClearAll') Cmd('SelFix Sequence '..s..' Cue '..cn) Cmd('At Sequence '..s..' Cue '..cn) M.V(s,cn) end end end end) "
        "Cmd('ClearAll') S('son',M.N) "
        "pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_cue.txt','w') f:write(table.concat(M.B,string.char(10))) f:close() end)")
    return [l1, l2]


def cue_icerik_coz(satirlar):
    """[(adres, değer)] -> ({seq: {ad, cueler: {cue: {ad, recipe, deger: {fid: {ozellik: [adım değerleri]}}}}}}, hata)."""
    out, son = {}, None
    for a, v in satirlar:
        p = str(v).split(";")
        try:
            if a == "q":
                if p[1] == "yok":
                    out.setdefault("_yok", []).append(p[2] if len(p) > 2 else p[0])
                else:
                    out[str(int(p[0]))] = {"ad": p[1].strip(), "cueler": {}}
            elif a == "c":
                q = out.setdefault(str(int(p[0])), {"ad": "", "cueler": {}})
                q["cueler"][_cue_ad(p[1])] = {"ad": p[2].strip(), "recipe": int(float(p[3] or 0)), "deger": {}}
            elif a == "v":
                q = out.setdefault(str(int(p[0])), {"ad": "", "cueler": {}})
                cu = q["cueler"].setdefault(_cue_ad(p[1]), {"ad": "", "recipe": 0, "deger": {}})
                adim = []
                for x in p[4].split("/"):
                    try:
                        adim.append(round(float(x), 2))
                    except ValueError:
                        adim.append(None)
                cu["deger"].setdefault(p[2].strip(), {})[p[3].strip()] = adim
                try:
                    if len(p) > 5 and p[5] not in ("", "nil"):
                        cu.setdefault("faz", {}).setdefault(p[2].strip(), {})[p[3].strip()] = round(float(p[5]), 2)
                except ValueError:
                    pass
            elif a == "son":
                son = v
        except (ValueError, IndexError):
            continue
    if son is None and not out:
        return {}, "Konsoldan cevap gelmedi (OSC geri bilgi ayarı: Ayarlar > grandMA3 canlı bağlantı)."
    return out, ""


def _cue_ad(x):
    v = round(float(x), 3)
    return str(int(v)) if v == int(v) else str(v)


def _oku_bekle(baglanti, dinle_port, lua, dosya_ad, sure=20.0):
    """Ortak okuyucu: lua'yı yollar; OSC mesajlarını ya da (onPC aynı bilgisayarda) %TEMP% dosyasını 'son' gelene kadar toplar."""
    import os
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("0.0.0.0", int(dinle_port)))
    except OSError as e:
        return None, f"{dinle_port} portu dinlenemedi: {e}"
    s.settimeout(0.4)
    dosya = os.path.join(os.environ.get("TEMP") or os.environ.get("TMP") or ".", dosya_ad)
    t0 = time.time()
    osc_hazirla(baglanti, dinle_port)
    baglanti.komut(hucre_fid_lua())
    for x in (lua if isinstance(lua, list) else [lua]):
        time.sleep(0.05)
        baglanti.komut(x)
    satirlar, bitis = [], time.monotonic() + sure
    try:
        while time.monotonic() < bitis:
            try:
                p, _ = s.recvfrom(65535)
                adres, args = osc_coz(p)
                a = adres.rsplit("/", 1)[-1]
                satirlar.append((a, str(args[0]) if args else ""))
                bitis = max(bitis, time.monotonic() + 2)
                if a == "son":
                    break
                continue
            except socket.timeout:
                pass
            except Exception:
                continue
            try:
                if os.path.getmtime(dosya) >= t0 - 1:
                    time.sleep(0.3)
                    with open(dosya, encoding="utf-8", errors="replace") as f:
                        satirlar = [tuple(x.partition("|")[::2]) for x in f.read().splitlines()]
                    break
            except OSError:
                pass
    finally:
        s.close()
    return satirlar, ""


def cue_icerik_oku(baglanti, dinle_port, seqler, osc_satir=2, sure=30.0):
    yerel = baglanti.hedef[0] in ("127.0.0.1", "localhost", "::1") or baglanti.hedef[0] in _yerel_ipler()
    sat, hata = _oku_bekle(baglanti, dinle_port, cue_icerik_lua(seqler, osc_satir, osc_dene=not yerel), "muzik_cue.txt", sure)
    if sat is None:
        return {}, hata
    return cue_icerik_coz(sat)


def recipe_kesif_lua(havuz=21, no=1, osc_satir=2, osc_dene=True, en_cok=600):
    """Elle yapılmış recipe preset'in iç yapısı: preset'in ve alt nesnelerinin (recipe satırları, değer kaynakları)
    bütün property adları ve değerleri. Mesaj r|yol;sınıf;property;değer. Preset'e recipe yazmanın komut satırı
    karşılığı kılavuzda yok: exe bu adlarla Lua'dan yazacak."""
    return _lua(
        "local Q=string.char(34) local function T(s) return (tostring(s or ''):gsub('[;|%c]',' '):gsub(Q,'')) end "
        f"local B={{}} local OK={'true' if osc_dene else 'false'} local N=0 "
        f"local function S(a,v) N=N+1 if N>{int(en_cok)} then return end B[#B+1]=a..'|'..v if OK then local r=Cmd('SendOSC '..(MZO or {int(osc_satir)})..' '..Q..'/muzik/'..a..',s,'..v..Q) "
        "if tostring(r):lower():find('illegal') then OK=false end end end "
        "local function D(o,yol,d) local c=tostring(pcall(function() return o:GetClass() end) and o:GetClass() or '') "
        "local ok,n=pcall(function() return o:PropertyCount() end) for j=0,(ok and n or 0)-1 do local pn=o:PropertyName(j) "
        "local ok2,v=pcall(function() return o:Get(pn) end) if ok2 and type(v)=='userdata' then local ok3,a=pcall(function() return v:ToAddr() end) v=ok3 and a or tostring(v.name or v) end "
        "S('r',yol..';'..c..';'..T(pn)..';'..T(v)) end "
        "if d<3 then for i,ch in ipairs(pcall(function() return o:Children() end) and o:Children() or {}) do D(ch,yol..'.'..i,d+1) end end end "
        f"local ok,e=pcall(function() local p=DataPool().PresetPools[{int(havuz)}][{int(no)}] if not p then S('son','yok') return end D(p,'P',0) end) "
        "if not ok then S('son','hata '..T(e)) else S('son',N) end "
        "pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_recipe.txt','w') f:write(table.concat(B,string.char(10))) f:close() end)")


def recipe_kesif(baglanti, dinle_port, havuz=21, no=1, osc_satir=2):
    yerel = baglanti.hedef[0] in ("127.0.0.1", "localhost", "::1") or baglanti.hedef[0] in _yerel_ipler()
    sat, hata = _oku_bekle(baglanti, dinle_port, recipe_kesif_lua(havuz, no, osc_satir, osc_dene=not yerel), "muzik_recipe.txt", 12.0)
    if sat is None:
        return [], hata
    out, son = [], None
    for a, v in sat:
        if a == "r":
            p = (v.split(";") + ["", "", "", ""])[:4]
            out.append({"yol": p[0], "sinif": p[1], "ad": p[2], "deger": p[3]})
        elif a == "son":
            son = v
    if son == "yok":
        return [], f"Preset {havuz}.{no} masada yok"
    if son and son.startswith("hata"):
        return out, "Konsolda hata: " + son[5:]
    return out, ("" if out else "Konsoldan cevap gelmedi")


def preset_oku_lua(havuz, no, osc_satir=2, osc_dene=True):
    """Masadaki preset'in DEĞERLERİ (numara değil): preset programmer'a alınır (SelFix + At Preset), seçimdeki her fikstürün
    her özelliği GetProgPhaser ile okunur (tek değer ya da phaser adımları + faz), fikstür tipi de yazılır.
    Mesajlar cue okuyucuyla aynı: v|havuz;no;fid;ozellik;adimlar;faz;genislik  t|fid;tip. 1. satır cue_icerik_lua'nın yardımcıları."""
    l1 = cue_icerik_lua([0], osc_satir, osc_dene)[0]
    h, n = int(havuz), int(no)
    l2 = _lua(
        "local M=MZC local S,T=M.S,M.T pcall(function() "
        f"Cmd('ClearAll') Cmd('SelFix Preset {h}.{n}') Cmd('At Preset {h}.{n}') "
        "local i=SelectionFirst() while i do local sf=GetSubfixture(i) local fid=M.P(function() return sf.fid end) or '' "
        "if MZF then fid=MZF(sf,fid) end local tp=M.P(function() local t=sf:Get('FixtureType') return type(t)=='userdata' and t.name or t end) "
        "S('t',T(fid)..';'..T(tp)) i=SelectionNext(i) end "
        f"M.V({h},{n}) end) Cmd('ClearAll') S('son',M.N) "
        "pcall(function() local f=io.open((os.getenv('TEMP') or '.')..'/muzik_preset.txt','w') f:write(table.concat(M.B,string.char(10))) f:close() end)")
    return [l1, l2]


def preset_oku(baglanti, dinle_port, havuz, no, osc_satir=2, sure=12.0):
    """Dönüş ({deger: {fid: {ozellik: [adımlar]}}, faz: {...}, tip: {fid: tip}}, hata)."""
    yerel = baglanti.hedef[0] in ("127.0.0.1", "localhost", "::1") or baglanti.hedef[0] in _yerel_ipler()
    sat, hata = _oku_bekle(baglanti, dinle_port, preset_oku_lua(havuz, no, osc_satir, osc_dene=not yerel), "muzik_preset.txt", sure)
    if sat is None:
        return {}, hata
    tip = {}
    for a, v in sat:
        if a == "t":
            f, _, t = v.partition(";")
            tip[f.strip()] = t.strip()
    ic, hata = cue_icerik_coz([x for x in sat if x[0] != "t"])
    cu = ((ic.get(str(int(havuz))) or {}).get("cueler") or {}).get(str(int(no))) or {}
    if not cu.get("deger"):
        return {}, hata or "Preset'ten değer okunamadı (preset boş ya da OSC geri bilgi kapalı)"
    return {"deger": cu["deger"], "faz": cu.get("faz") or {}, "tip": tip}, ""
