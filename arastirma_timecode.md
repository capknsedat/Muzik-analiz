# Timecode'da cue mantığı: araştırma özeti

Kaynak etiketleri: [MA] resmi MA kılavuzu ya da MA yetkilisinin forum cevabı, [Top] topluluk (forum, kurs, blog), [Sat] satıcı blogu ya da araç belgesi. Bölüm 2'de İngilizce tam rapor ve tüm linkler var.

## Bu araştırmadan exe'ye ne geçti
- **Vuruşlar (cue cue).** Her vuruş kendi cue'suna Goto, ardından Off. Profesyonellerin "1-2-3-4 dönen buton" figürünün kesin hâli: Restart Mode ve Wrap Around'a bağlı kalmıyor. [Top: VLA; MA: Goto]
- **Uzun dört dörtlük kick.** 4 ölçüden uzun bölümlerde her vuruş yerine BPM'li phaser önerisi. "Sequence yaz" ekranı tekrar başına 8'den fazla vuruş varsa "tek cue + phaser" öneriyor. [Sat: TicketFairy; MA: Speed Master]
- **Switch Off = Playbacks Off.** Şarkı bitince timecode'un açtığı her şey kapanıyor. Plugin bunu kendisi deniyor. [MA: Timecode Settings]
- **KURULUM.txt'ye eklenenler.**
  - Katmanlarda Off When Overridden, ANA'da Swap/Kill Protect. [MA: Sequence Settings]
  - Sönüş için Out Fade. [MA: Sequence Sheet]
  - Saniyede 3 flaştan fazla kullanmama. [Sat]
  - MP3 ses sorunları: Third Party Software / EULA, Sounds havuzu 100 MB, Sound Out master, onPC'de Audio Out Device. [MA forum, MA kılavuzu]
- **Reaper'dan dönüşte MArkers tarzı yazım.**
  - Şerit adında [Goto], [Flash], [Temp], [Go+].
  - Olay adında <giriş/çıkış> fade.
  - "Q12" ile elle cue numarası: aynı numarayı tekrar yazınca o cue'ya geri dönülüyor, yani sıra dışı akış.

## Temel kurallar (kısa)
1. **Şarkı başına yapı.** Her şarkının kendi timecode'u var; çok şarkıda şarkı başına bir saat (01:00:00, 02:00:00). ANA sequence'a ek olarak katman sequence'ları kuruluyor: vuruş, strobe, blinder, efekt/phaser, pixel. [Top: Starshine, VLA; Sat: gmatoolbox]
2. **Goto mu, Go+ mı?** Bölüm değişiminde Goto: geri sarınca da doğru çalışır, tracking değerlerini yeniden basar. Doğrusal adımda Go+. [MA: Cue playback]
3. **Flash ile Temp arasındaki fark.**
   - Flash süre kullanmaz; anlık tam açar, bırakınca kapanır.
   - Temp cue süresine, kapanma süresine ve master fader'a uyar. Sönüşü olan vuruşlar için Temp ya da Goto + Off kullanılır.
   [MA: Flash / Temp keyword]
4. **Çok cue'lu sequence'ta Flash/Temp hangi cue'yu çalar?**
   - Restart Mode = First Cue ise hep cue 1.
   - Next Cue ise her basışta sıradaki cue (forum bilgisi, kesin teyitli değil).
   - Current Cue + Load ile cue elle seçilir.
   - Bizim Goto + Off yöntemi bunların hiçbirine muhtaç değil.
   [MA: Sequence Settings; Top: MA forum 6029, 68040]
5. **Sıkışık vuruşlar.** Timecode'dan Go+ ile vuruş, önceki sönüş bitmeden gelirse sönüşü keser. Aynı sequence'ta vuruşlar arasında boşluk bırakılmalı ya da iki sequence sırayla kullanılmalı. [Top: MA forum 68575]
6. **Dramaturji (yalnız senaryo için).**
   - Her vuruşu çakmak yerine vurgulu vuruşlar seçilir: bölüm başları, snare fill, stab, impact.
   - Drop öncesi kısa karanlık, ardından tek vuruş, sürekli bombardımandan daha güçlü durur.
   - İlk drop ile ikinci drop birbirinden farklı kurgulanır; en büyüğü sona saklanır.
   - Sakin bölümlere "nefes" cue'ları konur.
   [Sat: TicketFairy, Uking]
7. **Bir look nasıl cue'lanır?** (Bu kısım senin işin; exe ışık yazmıyor.)
   - Preset ile çalışılır, sabit değerle değil.
   - Cue part'lara grup grup ayrılır.
   - Hareketli ışıklarda MIB kullanılır.
   - Phaser'lar speed master'a bağlanır.
   [MA; Top: MA forum 61888]
8. **MP3'ü konsola alma.**
   - Sounds havuzunda Import ile; dosya show'un içine kaydedilir.
   - Timecode'da ses bir track'e atanır, dalga formu görünür.
   - TC Slot Internal ise Go ile başlar.
   - Alternatif yol: DAW'dan LTC ya da MTC.
   [MA: Sounds Pool, Tracks; MA forum 68493, 69978]

Not: İspanyolca ve Portekizce aramalarda Arjantinli, Brezilyalı ya da Meksikalı programcılardan yazılı kaynak çıkmadı; çıkanlar satıcı bloglarıydı. O topluluklar daha çok YouTube'da paylaşıyor ve video içerikleri buradan okunamıyor.

---

# 2. Tam rapor (İngilizce)

# How programmers turn an MP3 into a grandMA3 timecode show

**Source tags:** [MA] = official MA help or an MA staff/admin forum reply. [Comm] = community forum, course or blog. [Vend] = vendor or fixture-seller blog, or a third-party tool's docs. [Inf] = my own inference for you to encode; no source states it.

**What the sources could and couldn't give:**
- The MA manual lists timecode tokens only as a screenshot (the "Select Token" pop-up), so nowhere in MA's text is there a full token list. The token list in §2 is put together from the executor key functions, the timecode event text and a third-party tool's mapping.
- Spanish and Portuguese searches turned up only fixture-seller blogs, with nothing from Argentine, Brazilian or Mexican programmers. Searches did not return Reddit threads. Blue Room returned errors. Most of the musical rules in §4 come from vendor blogs and are flagged as such.

---

## 1. Show structure

- **One sequence per song, each song at its own timecode hour.** Song 1 at 01:00:00, song 2 at 02:00:00, and so on. One source adds a 60 s pre-roll and a reset cue on the first frame of each song so nothing bleeds into the next song [Comm: Starshine, VLA]. On EOS/CuePoints too, the usual approach is "each song gets its own hour block" [Comm: ETC forum].
- **Each event stores an absolute time.** A song placed at the wrong hour means moving every event. `Offset TC Slot` shifts the whole show (an event at 1m00 fires at 1h01m00 with a 1h offset). VLA calls it latency compensation, not where events live [MA: Timecode Settings; Comm: VLA].
- **Extra sequences for layers are common.** MA staff show a hit/decay sequence driven by Go+ [MA forum 68575]. A third-party tool creates one sequence per "subtrack", named `TC#:ST#`, each with its own action (Flash/Temp/Go+/Goto/Top/Toggle) [Vend: gmatoolbox Timecode Creator]. One user built a sequence per song and later merged them into a master sequence at cue offsets 1000, 2000, … [Comm: MA forum 7579].
  - **Model to encode [Inf]:** per song, one main "look" sequence (Go+/Goto, tracking) plus up to N layer sequences (hits/flash, strobe, blinder, FX/phaser, pixel). Each layer sequence gets its own track in one track group.
- **Timecode show settings [MA: Timecode Settings]:**
  - `Duration` stops shows starting outside their time range.
  - `Switch Off = Playbacks Off` turns off every playback the show started when the show stops. This is a free end-of-song reset.
  - `Playback and Record = Manual Events` is the default. Under it, follow/time cues inside sequences are not duplicated as events.
- **Tracking vs cue-only:** tracking is a per-sequence setting [MA: Sequence Settings]. `Release First Cue` adds Release=Yes to cue 1, making it a clean reset [MA]. Per-cue `Release` and `Assert` / `X-Assert` force tracked values [MA: Sequence Sheet]. Goto "also asserts tracked values, so the visual result can be different than a normal Go" [MA: Cue playback]. Encode Goto for jumps and random access, and Go+ for linear stepping.
- **Effect masters:** keep one dedicated speed master per effect group, and start each song with a command that sets that master to the song's BPM [Comm: MA forum 61888, scoobytoobins].
- **Live control:** keep 10–20% of the show on faders, plus a safety look [Comm: Starshine].

## 2. Trigger tokens and Flash/Temp behaviour

**Events and status.** An event's token runs when the cursor reaches it. Some tokens, Flash for example, carry an On/Off status that changes the timeline icon [MA: Timecode Events 2.3/2.4]. So a hit is an **On event plus an Off event**, unless the token is self-contained (Go+, Goto, Top, Off). The manual doesn't spell out the On/Off-pair reading; it follows from the status text [Inf]. Recording works by pressing the target executor's key or moving its fader, and fader moves become subtracks [MA: Record; Tracks].

**Executor key functions** (the same verbs appear as tokens) [MA: Assign Object to an Executor]:

| Token | MA definition | Typical timecode use [Inf/Comm] |
|---|---|---|
| Go+ | next cue, uses fade and delay | step a song's look list; step a hit chase |
| Go- | previous cue with its fade | rarely used |
| Goto (cue) | jump to a named cue | section changes; safe for scrubbing |
| Top | "fades to the first cue" | reset a layer at section start |
| Flash | on, virtual intensity 100 while held | hits and bumps |
| Temp | on while held | hits that need cue timing |
| Toggle | flips on/off | latching FX on/off |
| On / Off | on / off | start or stop a phaser layer; end-of-song clear |
| Swap | own master full, all others zero | solo/blackout-other moment, used sparingly |
| Kill | this sequence on, all others off | hard section reset |
| Load | preloads a cue for the next Go/Temp | choose which cue the next hit plays |
| Pause | holds fades, delays and phasers | freeze moments |

- Valid track targets: Sequence, Sound, Timecode, TCSlot, Preset, Group, Master [MA: Tracks 2.4]. Master tracks drive fader levels through subtracks.

**Flash vs Temp:**
- **Flash** overrides the master to full "without using times". A disabled executor turns on "using zero timing". Flash Off restores the master [MA: Flash Keyword]. Hits are instant, with no fade-in or fade-out.
- **Temp** "follows cue timing, off timing, and the position of the master fader" [MA: Temp Keyword]. Use Temp when a hit needs a fade-out or decay (stored out-fade or Off time).

**Which cue plays on a multi-cue sequence:**
- **`Restart Mode`** sets where an executor resumes after it turns off: First Cue, Current Cue, or Next Cue [MA: Sequence Settings].
  - First Cue: every Flash or Temp plays cue 1. A forum user confirms Flash "activated" cue 1 [Comm: MA forum 6029].
  - **Next Cue: each Flash/Temp press plays the next cue.** This is how to cycle hits 1-2-3-4 [Comm: MA forum 68040, Kore, unconfirmed by the poster].
  - Current Cue plus `Load n` chooses the cue explicitly; an MA forum user recommended Temp + Current Cue + Load [Comm: MA forum 6029].
- **`Wrap Around`:** Go after the last cue returns to cue 1, needed for endless cycling. It is disabled automatically if the Off cue has a trigger [MA].
- **`Off When Overridden`:** the sequence turns off when other sequences take all its attributes [MA]. Turn it on for layer sequences so stale layers drop out. The timeline shows an icon when this happens [MA: Events].
- **`Swap Protect` / `Kill Protect`:** protect a sequence from Swap or Kill actions [MA]. Set them on the base look and the "house" sequence.
- **`Master Go`** (when Auto Stop is off): raising the fader from 0 does None, Go, On or Top [MA].
- **Timing caveat:** with timecoded Go+, a hit that arrives before the previous decay has finished cuts the decay off. Manual Go+ did not [Comm: MA forum 68575]. Encode a minimum gap between hits on the same sequence, or alternate between two sequences [Inf].

## 3. Hit programming

- **Plan the cycling figures before you sit at the desk.** Decide which multi-cue buttons step through their cues on a pulse, and at what beat multiple [Comm: VLA].
- **Flash vs Goto+Off:**
  - Flash: zero time, full on, instant release [MA].
  - Temp or Go+: cue fade plus out-fade or Off time.
  - Hit/Decay cue pairs driven by Go+ give a snap-in with a swept decay [Comm: MA forum 68575].
  - Use hard cuts for musical hits and crossfades for dramatic changes [Vend: Vellolight].
- **Duration and fade-out:** blinder hits last 1 beat to 1 bar, with a 0.5–1 s fade-out. Holding longer "flattens the effect" [Vend: Uking]. Strobe runs of more than 10–15 s annoy the audience [Vend: Litelees].
- **Phasers instead of per-hit events:**
  - Speed masters run 0–225 BPM. Speed master 16 is the BPM master and follows incoming audio [MA: Speed Masters].
  - Assigning the same speed master to several elements keeps them in sync.
  - Phasers, cues and parts can take a Speed Master and a Speed Scale [MA: Sequence Sheet].
  - Cues can also use Sound or BPM trigger types [MA: Sequence Sheet].
  - Starting phasers from timecode can be non-deterministic; there is an MA forum thread titled "Timecode + Phaser in Recipe non-deterministic start" [Comm].
- **When to stop per-hit events:** hit major structural moments, not every beat [Vend: TicketFairy kinetic]. Save the big effects for the climax [Vend]. A handful of full blinder hits per hour, not one per song [Vend: Uking].
  - Rules to encode [Inf]:
    - Per-hit events only on accented hits: section downbeats, snare fills, stabs, impacts.
    - For four-on-the-floor sections longer than 4 bars, switch to a BPM-locked phaser.
    - Never more than about 3 flashes per second of full-white bumps. Uking cites this guideline; the photosensitive range is 3–30 Hz [Vend: Litelees].

## 4. Musical mapping and emotion (mostly vendor or community, low authority)

- **Intro, verses, quiet parts:** static or dim looks. Washes and backlight hold, and spots stay static as backlight [Vend: TicketFairy, Starshine]. Pixel bars slow down and darken in verses and builds [Vend: Starshine].
- **Build-up:**
  - Cool single tones, dark shades, slow movement [Vend: DJClub].
  - Strobe rate ramps from 1 Hz to 20 Hz over 8 bars, timed to a riser or snare roll [Vend: Litelees].
  - Low-level blinder teasers in the pre-chorus; stutter pulses on the snares well below strobe speed [Vend: Uking].
  - Darken to dark or one colour for the last bar [Vend: Uking].
  - "A brief blackout followed by a single flash on the drop can outperform a continuous onslaught" [Vend: TicketFairy].
  - **Safety rule:** never full venue blackout. Exits and egress lighting stay on [Vend: TicketFairy].
- **Drop/chorus:**
  - Instant switch to high-contrast warm colour or white strobe; the bigger the colour jump, the bigger the impact [Vend: DJClub].
  - Beams for aerial impact, pixel chases, waves and bursts on the beat [Vend: Starshine].
  - A synchronised mover sweep on the bass drop; whole-rig unison wave or colour change [Vend: TicketFairy].
- **First vs later drops:**
  - Example from TicketFairy: strobe plus blinder for the first drop, fast pan/tilt for the second.
  - Run about 50 of 200 movers as the base and keep the rest for accents [Vend].
  - Blinders on the first chorus entry and the biggest final chorus [Vend: Uking].
  - Encode an escalation [Inf]: the last chorus adds blinders and the full beam fan the first chorus didn't have.
- **Breakdown:** cut most movers, then a dim backlight or slow gobo. Program "breather" cues [Vend: TicketFairy].
- **Outro:** gradual return to amber or warm white [Vend: DJClub]. Final chord gets a blinder hit, then a slow fade [Vend: Uking].
- **Colour:**
  - By genre and mood: red = aggressive (techno, hardstyle); blue/teal = deep, immersive; purple = intimate (R&B, trap); amber/yellow = energy, used on drops [Vend: DJClub].
  - Pairs: cyan+magenta, crimson+white strobe, navy+lime for chill breaks [Vend: DJClub].
  - Limits: four colours at most at once [Vend: DJClub]. One dominant colour, one supporting colour, plus white for faces [Vend: Starshine].
- **Strobes and featured moments:** strobes for drum hits, drops, reveals and endings, never continuous from song 1 [Vend: Starshine]. Strobe bursts on snare hits; colour changes on motifs [Vend: TicketFairy BPM].
- **Riffs and melodies → pixel/LED chases** [Inf]: suggested by the motif and pixel-chase guidance, but no source states it directly.
- **ColorStrike-style panels and lasers:** I found no section-mapping guidance beyond "lasers paint the sky in quiet sections" [Vend: TicketFairy].

## 5. Concrete workflows

1. **VLA rehearsal workflow** [Comm]:
   - Get the striped audio and map hours and pre-roll.
   - Map structure in bars and beats before placing hits.
   - Plan the cycling figures.
   - Keep the event list as data (cue, label, time).
   - Stamp roughly with the track playing, then refine against a visible beat grid.
2. **Starshine** [Comm]: DAW (Reaper/QLab) → MTC through loopMIDI on onPC, or LTC on a spare output → TC slot → timecode show. Program only once the clock is rolling. Mirror song markers. Play each song once to catch rough hits, then nudge to the exact frame. Build presets first.
3. **Reaper markers → MA3** [Vend: gmatoolbox Timecode Creator]:
   - Input is .rpp or CSV markers, one marker per cue.
   - Marker-name flags: `#Fx` fade, `#FF` fade equal to cue length, `#FC` follow, `#Lx` length.
   - Each subtrack becomes its own sequence with an action of Flash, Go+, Toggle, Temp, Top or Goto.
   - Output is a macro or a direct console import.
   - TimecodeMAte does the same live from Reaper, but is listed for grandMA2 only [Vend].
4. **ETC/CuePoints scrub-and-check loop** [Comm]: Learn mode stamps GO presses. Then jump back 10 s, check, and nudge in 33 / 100 / 500 / 1000 ms steps. Nudges below about 33 ms are pointless because of seat-to-seat audio latency.
5. **On MA3 itself** [MA: Create a Timecode Show]: TC Slot = Internal (starts on Go) → record by pressing executor keys while time runs (each key creates a track) → or add events manually ("Add multiple events" takes a count and interval, useful for beat grids) → stop with Off.

## 6. Getting the MP3 into grandMA3

- **Formats:** WAV, MP3, OGG Vorbis are listed in the 2.4 supported-formats page; the copy I could read is the Japanese mirror (tamatech.co.jp) [MA (mirror)].
  - MA admin: MP3 playback requires **Third Party Software** to be enabled in the EULA/settings. Don't convert to WAV, because pool space is limited [MA forum 68493].
- **Import:** edit a Sounds pool object → Import → choose the file, or use Show Creator import. The disk folder is `gma3_library/media/sounds` [MA: Sounds Pool].
  - The file is stored in the show; FilePath stays blank unless the sound is linked to disk [MA admin, forum 69978].
  - Sounds pool limit is 100 MB, all media pools together 200 MB [MA].
- **In the timecode show:** assign the sound object to a track. The waveform shows, and no events can be added to the sound track [MA: Tracks]. Set TC Slot = Internal so the cursor moves without external timecode [MA admin, forum 69978].
- **Output:**
  - Sound plays only on a GlobalMaster, IdleMaster or Standalone station [MA: RN 2.0; Sounds Pool].
  - It needs the Sound Out master raised, a physical output, and a master assigned to the sound [MA: Sounds Pool].
  - On onPC: Local Settings → Sound → Audio Out Device [MA: onPC settings].
  - Test with Go+ on the sound pool object. A no-audio bug was reported on 2.5 macOS [Comm: forum 69978].
- **Alternative:** LTC/MTC from a DAW, with the song's first frame at HH:00:00:00 plus pre-roll [Comm: Starshine, VLA]. For the internal sound, align events to the waveform, and `Offset TC Slot` lets you place songs at their hour [MA].

## 7. How a look is actually cued

- **Presets, not hard values:** "ALWAYS USE PRESETS"; build colour, position and beam presets first [Comm: MA forum 61888; Starshine]. Use Groups for phasers so a venue repatch is quick [Comm].
- **Cue timing** [MA: Sequence Sheet]:
  - Fade covers non-snap attributes and rising dimmers. Delay is the wait before the fade starts.
  - **Out Fade / Out Delay** cover falling dimmers only, and default to In Fade / In Delay. This is how a snap-on hit with a 0.5 s decay is built.
  - Snap Delay sets when snap attributes change.
  - **Parts:** each cue part can store different attributes and timing, and the highest part wins when `Allow Duplicates` is on. One part per fixture group (spots, beams, washes, pixels, strobes) inside one cue is a valid structure [Inf, based on MA].
- **MIB** is set per cue part. Modes: Early, Late, UponGo, Defined, None. MIB Fade and MIB Delay settings; timing comes from the cue where the dimmer reopens [MA: Move In Black]. Encode it for movers that move between hits or sections.
- **Phaser cues:** store the phaser in a layer cue or part, assign a Speed Master with a Speed Scale, and set the BPM per song [MA; Comm].
- **Organising groups within a song** [Inf, from the sources above]:
  - The main sequence carries washes and base colour, plus spot/beam positions with MIB.
  - Layer sequences: Strobe (Flash), Blinder (Flash, 1 beat to 1 bar), Beam-FX (phaser, On/Off), Pixel (phaser or Go+ chase), Hits (Temp + Restart Next Cue + Wrap).
  - Each layer has `Off When Overridden`. The base look has Swap/Kill Protect.

## Sources

**MA official**
- https://help.malighting.com/grandMA3/2.3/HTML/timecode_events.html
- https://help.malighting.com/grandMA3/2.4/HTML/timecode_events.html
- https://help.malighting.com/grandMA3/2.3/HTML/timecode_settings.html
- https://help.malighting.com/grandMA3/2.3/HTML/timecode_create.html
- https://help.malighting.com/grandMA3/2.1/HTML/timecode_record.html
- https://help.malighting.com/grandMA3/2.4/HTML/timecode_tracks.html
- https://help.malighting.com/grandMA3/2.2/HTML/cue_sequence_settings.html
- https://help.malighting.com/grandMA3/2.2/HTML/cue_sequence_sheet.html
- https://help.malighting.com/grandMA3/2.2/HTML/cue_mib.html
- https://help.malighting.com/grandMA3/2.4/HTML/masters_speed.html
- https://help.malighting.com/grandMA3/2.2/HTML/keyword_flash.html
- https://help.malighting.com/grandMA3/2.2/HTML/keyword_temp.html
- https://help.malighting.com/grandMA3/2.3/HTML/executor_assign.html
- https://help2.malighting.com/Page/grandMA3/cue_playback/en/1.5
- https://help.malighting.com/grandMA3/2.3/HTML/sound_pool.html
- https://help.malighting.com/grandMA3/2.0/HTML/sound.html
- https://help.malighting.com/grandMA3/2.3/HTML/key_rn_v2_0.html
- https://help.malighting.com/grandMA3/2.4/HTML/onpc_onpc_settings.html
- http://www.tamatech.co.jp/help/grandma3_24/page/file_formats.html (Japanese mirror of the 2.4 manual)

**MA forum** (admin replies count as [MA], others as [Comm])
- https://forum.malighting.com/forum/thread/68493-mp3-music-into-soundpool/
- https://forum.malighting.com/forum/thread/69978-no-sound-output-from-timecode-despite-eula-accepted-correct-volume-multiple-file/
- https://forum.malighting.com/forum/thread/6029-change-active-cue-under-flash-button/
- https://forum.malighting.com/forum/thread/68040-when-flash-gets-released-go-next-cue/
- https://forum.malighting.com/forum/thread/68575-timecoded-go-yields-different-behaviour-to-manual-go/
- https://forum.malighting.com/forum/thread/61888-concert-lighting-methodology/
- https://forum.malighting.com/forum/thread/7579-merge-multiple-sequences-into-single-sequence/

**Community**
- https://vlaapp.com/guides/program-ma3-timecode-from-rehearsal.html
- https://www.starshinelights.com/blogs/news/grandma3-timecode-guide
- https://community.etcconnect.com/control_consoles/eos-family-consoles/f/eos-family/40732/a-better-way-to-program-to-tracked-music
- https://plsn.com/articles/feeding-the-machines/timecoding-a-rock-show/
- https://consoletrainer.thinkific.com/courses/grandma3timecode

**Vendor / tool docs**
- https://www.gmatoolbox.app/tools/timecode-creator/
- https://vldurnov.gumroad.com/l/TCMAte
- https://www.ticketfairy.com/blog/kinetic-festival-lighting-without-chaos-movement-cues-for-drops
- https://www.ticketfairy.com/blog/2025/08/23/lighting-for-bpm-festivals-timecode-vs-busking/
- https://www.litelees.com/blogs/advanced-strobe-dj-light-techniques/
- https://www.uking-online.com/en-us/blogs/stage-lighting-dmx-knowledge-hub/using-blinder-lights-to-build-hype
- https://www.djclublight.com/the-ultimate-guide-to-dj-stage-lighting-color-schemes-3-steps-to-rescue-a-cold-dance-floor/
- https://www.starshinelights.com/blogs/news/stage-lights-design-guide
- https://www.vellolight.com/article/programming-chases-cues-live-shows/

The SoundSwitch and MaestroDMX public docs I read did not describe how they map song sections to lighting. SoundSwitch's autoloops are 8–128-bar loops synced to the beatgrid: https://inmusicsupport.freshdesk.com/en/support/solutions/articles/69000847100-autoloops-explained