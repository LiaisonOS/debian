<h1 align="center">Liaison OS for Debian</h1>
<p align="center">
  <em>Explore. Connect. Respond.</em><br>
  <em>Explorer. Connecter. Répondre.</em>
</p>

<p align="center">
  <a href="https://liaisonos.com"><img src="https://img.shields.io/badge/Version-3.0-f59e0b?style=for-the-badge" alt="Version 3.0"></a>
  <a href="https://liaisonos.com/download"><img src="https://img.shields.io/badge/Download-ISO-22c55e?style=for-the-badge" alt="Download ISO"></a>
  <a href="https://opensource.org/licenses/MS-PL"><img src="https://img.shields.io/badge/License-Ms--PL-3b82f6?style=for-the-badge" alt="License Ms-PL"></a>
  <a href="https://va2ops.ca"><img src="https://img.shields.io/badge/Author-va2ops.ca-8b5cf6?style=for-the-badge" alt="Author"></a>
</p>

<p align="center">
  A bilingual (FR/EN) Debian-based Linux distribution purpose-built for amateur radio emergency communications.<br>
  Boot from USB, connect your radio, and you are on the air — with JS8Call, Pat-Winlink, VARA, VarAC, YAAC, fldigi, and a YAAC SAR plugin ready to go.
</p>

---

## Français | English

<table>
<tr>
<td width="50%" valign="top">

<h3>Français</h3>

<p>LiaisonOS (FR/EN) basée sur Debian pour radioamateurs.</p>

<p><strong>Mainteneur :</strong> <a href="https://va2ops.ca/fr/">Sylvain Deguire (VA2OPS)</a></p>

<p>
📖 <a href="FUTURES_fr.md">Documentation</a><br>
💾 <a href="https://liaisonos.com/download">Téléchargements ISO</a><br>
⚠️ <a href="DISCLAIMER.md">Avis de non-responsabilité</a>
</p>

</td>
<td width="50%" valign="top">

<h3>English</h3>

<p>LiaisonOS (EN/FR) Debian-based Linux for Ham Radio.</p>

<p><strong>Maintainer:</strong> <a href="https://va2ops.ca">Sylvain Deguire (VA2OPS)</a></p>

<p>
📖 <a href="FUTURES.md">Documentation</a><br>
💾 <a href="https://liaisonos.com/download">ISO Downloads</a><br>
⚠️ <a href="DISCLAIMER.md">Disclaimer</a>
</p>

</td>
</tr>
</table>

---

## ✨ What's New in 3.0

### 📻 The Radio Pool — two radios, two modes, at the same time

- **No more single "active radio"** — bind each rig to its own USB adapter and every mode runs on a radio that can do the job
- **Field-tested two at a time** — two WSJT-X, two JS8Call and two separate Mesh25 nets, each with its own settings, logs and history
- **A band rule that protects your radios** — tick HF, VHF or UHF for each radio; a mode that needs another band refuses to start on it and says why
- **Mesh25, two nets on one computer** — each net keeps its own history, counters, map and tracking; mail is kept per callsign

### 🎛️ Radio Config — a new native app, rebuilt around the truth

- **A native LiaisonOS application that follows your hardware live** — plug or unplug an adapter and the list of your radios changes at once, with no reload button
- **A radio is known by its adapter**, not by a port number that changes with the plug order
- **"Connected" means connected** — a radio whose device is missing is switched off on the spot and cannot be switched back on until its device is there
- **One adapter belongs to one radio** — the app asks before it takes anything away from a radio
- **CAT and PTT tests run on the exact rig you selected** — testing one radio never keys another, and PTT releases by itself after 10 seconds
- **Audio levels in plain view** — the real numbers that are applied, with nothing hidden in a side script
- **Diagnostic report button** — writes what it found to a file in your Documents, no terminal needed

### 🧭 Your radio stays where you left it

- **Starting a mode no longer moves the radio** — the VFO flip that sent FT-817/857/897-class rigs to another frequency at every mode start is gone
- **The old automatic QSY at mode start is removed**
- **Nothing starts by itself** — GPS no longer starts on its own; the GPS sync app now takes a USB GPS as well as your phone, when you ask
- **Closing a mode** stops its application first and cleans up when it has really ended — no fixed waits

### 📬 Winlink and beacons

- **The Winlink station list opens filtered to the band your radio is on**
- **APRS beacon app** — choosing Manual takes the position from your profile
- **Data2G 1.0.0, out of beta** — the Data2G soundcard modem moves to its first full release and works on the sound card of the radio you picked; use the same Data2G version at both ends of a link

### 🗺️ Mesh25 desktop — download a map area for offline use

- **New ⬇ Area button on the desktop Mesh25 map** (not in the Android app) — downloads every tile of the area on screen, from the current zoom in to the depth you choose, into the offline cache
- **It tells you first** — the number of tiles and the time it will take are shown before the download starts
- **Re-download view** — refreshes the tiles of the area on screen, even those already in the cache

### 🔭 QtPredict — HF propagation, now a native app

- **Rewritten as a native LiaisonOS application** — it opens at once instead of making you wait
- **From and To your way** — a grid, coordinates, or find a US callsign or a city
- **Circuit reliability for each band, hour by hour** — pick your power and mode, press Predict, and read the whole day at a glance, with the current UTC hour shown
- **The path on the offline map** — same VOACAP engine underneath, no internet needed

### 🎨 Ten themes, and a desktop that follows you

- **A theme app restyles the whole desktop in one click** — Blue is the new default
- **The dashboard is visible on every workspace**, and there are two workspaces by default
- **Radio Config is on the taskbar**

### 💾 A key that remembers more, and new names

- **One set of JS8Call and WSJT-X settings per radio, and your contact logs**, are saved to your key — a bigger log is never replaced by a smaller one
- **Tools move from the old `et-` names to `li-`** — the folder on your key becomes `li-config` at the first save, and an older key is restored as it is

## ✨ What's New in 2.4.1

### 📡 Best antenna for target — the Field Logger now knows what your antennas do

- **New Antennas tab** in the Field Logger configures your whole station — Sloper EFHW, verticals, inverted-V NVIS, **Delta loop**, **Horizontal loop / skywarmer**, **Horizontal EFHW / NVIS**
- **Real NEC-2 modeling via PyNEC** — the actual radiation pattern is computed for each antenna on each band, no lookup tables, no approximations
- **Polar pattern overlay on the map** near your QTH — see the shape at a glance, popup shows peak/min gain and spread class (near-omni / directional / figure-8)
- **Click any QSO or park pin** → app tells you which antenna gives the best gain toward that station, with a color-coded line (green / amber / red) and the predicted gain in dBi
- **Takeoff-angle picker** on the map — switch between DX 12°, regional 22° and NVIS 50° views of the same antenna; the pattern reshapes dramatically per elevation
- **Peak-radiation estimator** derived from geometry tells you what elevation your antenna is actually best at, per band
- **Bands accept just names now** (`40m, 20m, 10m`) — auto-picks midpoint frequency; explicit `band:freq` still works for advanced users
- **Site lat/lon prefilled** from operator profile so the fixed-QTH case is a one-click default

### 📻 QtPatWinlink: manual RMS entry (offline gateway support)

- **New `+ Manual` button** for when Winlink's online RMS list can't refresh (no internet) or you need to reach an unlisted BBS
- Callsign, freq at **10 Hz resolution** (e.g. `7.10325 MHz`), bandwidth, and modem (VARA HF/FM, Winmor, Pactor, Packet)
- Entries persist across launches, editable via right-click, auto-selected after add so a single Connect click sends it
- Manual entries merge into the RMS table with an `M` badge; band/modem filters and favorites toggle work identically

### 🛰 QtGpsSync: grid save on partial success

- When the wall clock is more than a few seconds off from GPS, the clock-sync path could time out and silently drop the position too
- Fixed: if GpsSync got a valid GPS fix, the grid pushes to the Dashboard even when clock-sync fails — amber "clock sync failed — grid updated" state instead of red total failure
- Field Logger's top-right grid badge now honors manual `user.json` grid edits within 30 seconds (was stuck on stale coords from a previous GPS session)

### 📦 VarAC updated to 15.0.18

- The bundled Wine-based VarAC install refreshed with the latest upstream release

## ✨ What's New in 2.4.0

### 📮 BBS Publish missions

- **New push-side bulletin workflow** — LiaisonOS 2.4.0 adds a "publish when propagation is better" workflow for non-BBS-server operators
- **Compose in QtTermTCP** — new `[Bulletins]` tab with a plain-text Composer (matches the terminal palette; no rich editor, no ruler) and a read-only Outbox view against `~/.config/liaisonos/bulletins/`
- **Schedule in the Automation Editor** — each Mission card now carries a *Type* dropdown (*Winlink* / *BBS Publish*). BBS Publish cards show a Transport selector (Telnet / VARA HF), a bulletin picker that scans `pending/`, and per-transport credential fields (User + Password for Telnet, Callsign for VARA HF)
- **Daemon dispatch** — at slot time `li-automation` invokes headless `QtTermTCP --send-bulletin` against the target BBS, watches the session for a **BID** confirmation from LinBPQ, and moves the file from `pending/` → `sent/` on success with the captured BID and message number
- **Filesystem is the message bus** — bulletin store at `~/.config/liaisonos/bulletins/{pending,sent,failed}/`. Daemon writes status; QtTermTCP reads and watches via inotify. No IPC, no D-Bus
- **Same UDP progress feed** (`127.0.0.1:7456`) and `on_fail` retry policies (`retry_alt` / `retry_same`) as Winlink missions

### 🔧 AUTOMATION toggle works on the first click

- **Bug fixed** — after manually stopping a presence via the Dashboard STOP button, re-engaging AUTOMATION used to require two or three OFF/ON toggle cycles before the presence would come back up
- **Root cause** — the daemon's DEFER branch (stale `our_presence_mode` + no `current_mode` + engagement grace) swallowed the `start_presence` call on the engagement tick, then grace expired and auto-paused with a misleading "operator stopped X" message
- **Fix** — the daemon now clears stale presence ownership at the engagement edge, retries `start_presence` on a 5-second cadence while it owes one, and surfaces the actual failure reason (`rigctld unresponsive`, `supervisor: already in mode X`, `QSY failed`) as a desktop toast instead of silently retrying

## ✨ What's New in 2.3.9

### 📡 QSY Schedule per presence

- **Per-presence time-based QSY table** — each presence (JS8Call, VarAC, BBS Server, …) now carries a `qsy_schedule` of `{at: "HH:MM", qsy_khz: …}` events with optional `band`, `rig_mode`, `rig_bw`, `rig_levels` overrides
- **Catch-up on activation** — when a presence becomes active mid-day (operator engagement, daemon (re)start), the daemon fires the most-recent past entry so an overnight presence still adopts the right frequency at sunrise
- **JS8Call DialFreq sync** — the supervisor's pre-launch `JS8Call.ini` write is reused for in-presence QSY, so JS8Call's startup "force sync" never undoes a scheduled hop
- **Editable from the Automation Editor** — new QSY sub-block per presence card

### 📬 Winlink Mail Viewer launcher

- **New Applications → Ham Radio → *Winlink Mail Viewer* desktop entry** — launches QtPatWinlink in mail-only mode (`--mail-viewer`)
- **Spawns its own `pat http`** — read, compose and queue Winlink messages while a presence mode keeps the rig on VARA. No conflict, no Connect view, no second modem chain
- **Use case** — operator does mail housekeeping during a presence window without disturbing the active session

### 🔍 Smarter RMS picker in the Automation Editor

- **Switched to text-parsing `pat rmslist`** — `pat rmslist --json` doesn't exist in upstream Pat; the picker now parses the standard text output and works across every Pat version
- **Auto-derived band column** — when Pat doesn't print the band, the picker maps the frequency to the canonical amateur band (160m through 70cm)
- **Sort by distance** — closest gateways first; miles convert to km so mixed-unit Pat builds sort consistently
- **Live callsign filter** — substring match, client-side, so typing doesn't re-hit Pat (which can be 5–30 s round-trip)
- **Real errors inline** — no internet, callsign not configured, wrong mode → the picker shows Pat's exit code, stderr and the exact command instead of returning a silent empty list

### 🔧 No more bogus "operator override" after Save & restart

- **Long-standing bug fixed** — saving the schedule (*Save & restart* in the editor) would false-auto-pause automation ~30 s later with a misleading "operator launched 'varac'" toast, because the daemon's in-memory ownership flag was lost on restart
- **Daemon now adopts the in-flight presence on (re)start** when it matches the expected window — editing the schedule mid-presence is a no-op for the rig
- **Same fix covers** manual `systemctl --user restart liaisonos-automation`, daemon crash recovery, and toggling AUTOMATION off→on while a presence is running

## ✨ What's New in 2.3.8

### 🖥️ Automation Editor (web UI)

- **New Flask app** at Applications → Ham Radio → *Automation Editor*. Replaces hand-editing `~/.config/liaisonos/automation.json`
- **Presence cards** for JS8Call / VarAC / BBS Server with full modem dropdown (VARA HF, VARA FM, Mercury, HF 300, Pkt 1200, Pkt 9600)
- **Mission cards** with day-of-week picker, on_fail policy, alt_rms inline editor when `retry_alt` is selected
- **Integrated RMS picker** — queries `pat rmslist --json` for chosen modem + band, auto-builds `connect_url` from the selected gateway
- Validates with `li-automation validate` before saving · one-click daemon restart · timestamped backup on every save

### ⚡ Engagement toast — instant feedback

- Daemon's idle sleep changed from blocking 60-second wait to 2-second fast-poll on the pause flag
- Toggling AUTOMATION ON surfaces a desktop toast within ~2s naming the next scheduled event
- 30-second engagement grace window suppresses false auto-pause on rapid AUTOMATION toggle (race-condition fix)

### 🔔 Visible failures across the board

- Daemon errors that were silent in 2.3.7 (rigctld unreachable, mission failed, retry_alt exhausted, schedule reload error) now fire `notify-send` desktop toasts with explicit causes
- `DBUS_SESSION_BUS_ADDRESS` and `DISPLAY` are now set explicitly so notifications actually reach the XFCE tray from inside a systemd `--user` service

### ⚙️ System-wide systemd user service

- Unit moved from per-user `/etc/skel/.config/systemd/user/` to system-wide `/etc/systemd/user/`
- Every user — Live boot, HDD install, future accounts — gets it auto-enabled at session start
- No operator action, no skel-timing dependency

### 📡 Multi-modem BBS Server presence

- Presence schedule now accepts a `modem` field; daemon forwards it to the supervisor
- BBS Server presence can run with VARA HF, VARA FM, Mercury, HF 300, Pkt 1200, or Pkt 9600

### 🐛 Debug mode

- `LI_DEBUG=1` (env) or `--debug` (CLI) → per-tick state + notify-send rc + in-grace flag in the journal
- Enabled by default after `install-all.sh` — debug drop-in at `~/.config/systemd/user/liaisonos-automation.service.d/debug.conf`

## ✨ What's New in 2.3.7

### 🤖 Autonomous Comms Automation

- **New `li-automation` daemon** — runs scheduled Winlink check-ins and time-windowed presence modes (JS8, VarAC, BBS) without operator intervention
- **JSON-driven schedule** in `~/.config/liaisonos/automation.json` (example in `~/Documents/automation.example.json` with all features covered + N0CALL placeholders)
- **systemd `--user` service** — installs disabled, operator opts in with `systemctl --user enable --now liaisonos-automation`
- **Legal-compliance default**: daemon ships paused — Advanced/Supérieure certified operators only, per ISED rules

### 🟠 AUTOMATION Toggle in QtDashboard

- **New tile in the TOOLS group** — orange when ON, gray when OFF
- **File-backed state** at `~/.cache/liaisonos/automation-paused` (touch to pause, remove to engage)
- **Live-watched via QFileSystemWatcher** — when the daemon auto-pauses, the UI tile flips visibly in the same frame

### 🔁 Mission Orchestration: retry_alt

- **`on_fail: "retry_alt"`** — list of fallback RMS callsigns walked top-to-bottom
- Each alt entry can override mode, freq (via `connect_url`), `rig_mode`, `rig_bw`, `rig_levels`, `rig_memory`, `timeout_min` independently
- Example flow: primary fails → in-band 40m backup → cross-band 80m → cross-mode VHF fallback

### 🛡️ Operator-Safety Auto-Pause

- **Manual mode start while automation is ON** → daemon detects, writes pause flag, fires `notify-send` toast
- **Stopping the daemon's running presence** → same auto-pause + notification
- Daemon stays out of the way until the operator explicitly hands control back via the AUTOMATION tile

### 📡 Hamlib 5.0.0

- **Upgraded from Debian's 4.6.2** — newer rig backends, fresh PKT/data mode handling
- **FT-991A levels all settable via CAT** (SQL, RF gain, RFPOWER, MICGAIN, etc.) — enables true multi-band automation
- **Parallel install** — Debian's 4.6.2 stays at `/usr/bin/rigctld` as a one-line-revert fallback
- Built from upstream HEAD, deployed to `/usr/local/bin/rigctld` and `/usr/local/lib/libhamlib.so.5.0.0`

### 📬 QtPatWinlink Mode Additions

- **`--auto-mission` mode** — headless Winlink session driven by the daemon, no GUI window
- **UDP progress broadcast** on `:7456` with `mission_id`-keyed state events (Connecting, Active, Complete, Failed) — `li-listen` tails them in colour
- **`--mail-viewer` mode** — read/compose Winlink mail while a presence (JS8/VarAC) is on the air. Spawns its own `pat http` instance, no VARA touched, no modem chain disturbed

### 🎯 JS8Call DialFreq Sync Bug Fix

- **Long-standing bug fixed**: JS8Call's startup CAT sync would snap the rig back to its last-saved freq, undoing an automation QSY
- **The supervisor now writes the target freq into `JS8Call.ini` before launch** — JS8Call's "force sync" confirms the correct freq instead of overriding
- Enabled via new `ini_target` / `ini_key` fields on the `qsy-band` action

### ⛓️ qsy-band Fallback for Cross-Band Starts

- When the rig is on a band the new mode doesn't know about, the supervisor **falls back to the first defined band in the frequency table** instead of silently doing nothing
- Eliminates "rig stayed on 2m after starting JS8" surprise
- Mode JSON entry order now matters — put the most common HF default first

## ✨ What's New in 2.3.6

### 📻 No-CAT Radio Support

- **Digirig Lite, Digirig Mobile (No CAT), and Yaesu FTX-1** are now properly recognized as no-CAT setups via a `"cat": false` flag in their radio profile
- **CAT prechecks skipped automatically** — `service-active rigctld` and `device-exists /dev/et-cat` no longer block mode launches when the active radio doesn't have CAT
- **Pre-start actions skipped** — `prime-rigctld`, `qsy-band`, `set-radio-width` are bypassed (no more 5-second wait while the Hamlib Dummy fails to respond)
- **CAT status tile shows gray "N/A"** instead of red ✗ — only for radios explicitly flagged as no-CAT, so accidentally-disconnected CAT still shows red

### 🔄 Auto rigctld Restart on Radio Switch

- **Changing the active radio in the dashboard now reloads `rigctld`** in the right mode (Dummy for no-CAT, full CAT otherwise)
- **No more "unplug/replug USB" trap** — used to leave `rigctld` pinned to the previous radio's serial port and cause a cryptic "Rig Control Error" on the next mode start

### 🏷️ Dashboard Polish

- **Recent buttons use verbatim labels** — `<Mode> - <Modem>` format
- **Inline toast for soft errors** — replaces the modal dialog
- **Proactive launch guard** + friendly supervisor precheck messages

## ✨ What's New in 2.3.5.1

### 🗺️ YAAC / LiaisonSAR — Map Cache Restored

- **Long-standing offline-cache bypass fixed** — the plugin was silently falling back to the internet for every tile (root cause: a SELECT statement referencing a column missing from legacy cache databases, plus a saved `cacheDirectory` path that didn't match the operator's home after persistence-restore)
- **BlueMap-style smooth rendering** — tile-level paint replaces the old "regenerate the whole viewport" model. No more whole-map blanks during pan or zoom
- **Cache Only toggle** (LiaisonOS menu) — skip the internet attempt entirely on cache miss, eliminating network timeouts in known-offline operations
- **Patch Missing in View button** (Map Sources dialog) — downloads just the missing tiles in the current viewport plus a one-view buffer on each side
- **"Tile not in cache" placeholders** — missing tiles paint a labeled placeholder with their z/x/y coordinates instead of leaving a blank rectangle
- **et-persistence-restore self-heal** — when restoring a snapshot saved under a different username, `tile-sources.json`'s `cacheDirectory` is auto-corrected to the current `$HOME`

## ✨ What's New in 2.3.5

### 🗺️ LiaisonSAR — SAR Mapping for YAAC

- **Renamed and re-shaped** — the PNGTileLayer YAAC plugin is now **LiaisonSAR**, with a full Search-and-Rescue feature set
- **Offline PNG tile maps** with on-the-fly grayscale toggle for low-light or printed-map workflows
- **UTM grid overlay** with snap-to-scale at the standard cartographic ratios: 1:2,500 / 1:5,000 / 1:10,000 / 1:25,000 / 1:50,000 / 1:100,000 / 1:250,000 — grid spacing auto-adjusts to match
- **Persistent SQLite point store** — station positions and SAR objects survive a YAAC restart or crash, replay automatically next session
- **Operator names in click pop-ups** — auto-resolved from the LiaisonOS amateur-radio license database (US + Canada)
- **Configurable trail style** — triangle or circle markers, two sizes, solid or dashed lines, all-points or last-3 trail length
- **SAR evidence catalog** — typed markers for Clothing / Fire / Food / Shelter / Traces / Tools / Bags / Custom
- **Per-station Phase Out** — one lever now controls how long old positions stay visible (replaces YAAC's hidden 24h cap for restored stations)

### 🎛️ Menu Editor — Hide & Rename What You Don't Use

- **Web-based editor** — launch from the apps menu (_Menu Editor_), opens in a native window
- **Hide groups or modes** with checkboxes — including parametrized launchers (BBS server, BBS clients, etc.)
- **Rename anything** — Desktop label and Touch label independent per mode; group titles too
- **Empty input = use default**, type to override — clean mental model
- Settings written to `~/.config/liaisonos/dashboard-menu.overrides.json`, picked up by QtDashboard on next launch
- **One-click Reset** — restore the system defaults

## ✨ What's New in 2.3.4

### 🧩 Dashboard Menu — Fully Customizable

- **JSON-driven** — the mode menu is now defined in a single config file, not compiled into the dashboard
- **Hide modes you don't use**, reorder groups, rename labels, create your own custom groups
- **Live reload** — edit the file, the dashboard refreshes automatically (no restart)
- **One config, both UIs** — Desktop and Touch layouts share the same configuration
- **First-boot template** — documents every override option so customization is easy to discover

### 📐 Strip Mode — Reclaim Your Desktop

- **Collapsible Dashboard** — click `⮕ STRIP` and the Desktop dashboard animates to a slim 80 px vertical sidebar
- **Glanceable status** — clock, GPS, callsign, rig, CAT/audio, active mode, recent modes always on the right edge
- **One click to expand** — `⮜` brings it back to full size with a smooth 250 ms animation
- **Mode icons + short tags** — each recent mode shows an emoji icon and a 3-5 char abbreviation, configurable per-mode in the menu JSON

### 🛰️ GPS — Live 3-State Indicator

- **Red** — no GPS source connected
- **Yellow** — waiting for a fix or signal lost
- **Green** — fix active and streaming
- Signal loss is reported live, not on a delay

### 🧱 Modernized Brand Internals

- Configuration paths internally renamed to the LiaisonOS brand
- Compatibility layer keeps any legacy script working transparently
- Your callsign, radios, repeaters, VARA, VarAC, logger and POTA databases migrate themselves automatically the first time you restore your configuration on 2.3.4

## ✨ What's New in 2.3.3

### 📧 QtPatWinlink — Pat Winlink, the LiaisonOS way

- **Fully native Qt app** — no browser tabs, no context switching. Pat Winlink reimagined as a LiaisonOS-first experience
- **Touch Mode from day one** — designed for 7" tablets and car-mount screens
- **Inbox / Outbox / Sent / Archive** — one-tap fetch, mark-as-read, message viewer with reply/forward
- **Double-tap-to-connect RMS table** — band / mode / distance filters, favourites, last-selected memory
- **Session console** — live progress bar, smart Abort / Disconnect button, VARA & Mercury retry handling

### 📝 Pat Forms — Embedded

- **Full Pat Forms catalog** rendered inside the app via an embedded web view — pick, fill, send
- **Position reports** — submit your current GPS location to the active Winlink session in one tap

### ⚙️ et-supervisor — Hardened & Snappy

- **SIGCHLD-driven death detection** — dashboard updates the instant a modem closes (no more half-stuck modes)
- **Early state broadcast** — eliminates the "had to click Stop twice" lag
- **Zombie process handling** — closing VARA HF/FM now reliably ends the active mode
- **Thread-safety pass** — RLock-based state, cancellable waits, full reactor model

### 🔗 Mode Chains, Refined

- **QtPatWinlink in the chain** — each Winlink mode launches QtPatWinlink as a chain step; close the app, the whole mode shuts down cleanly
- **JS8Spotter ignore-exit** — JS8Spotter joins the JS8Call chain without taking JS8Call down when dismissed

## ✨ What's New in 2.3.2 / 2.3.1

### 🖥️ QtDashboard — Native C++ Dashboard

- **Fully native C++ Qt5 application** — replaces the Python/GTK et-dashboard. Faster, leaner, purpose-built for LiaisonOS
- **Embedded UTC clock with seconds** — no lag, always visible in the top bar
- **Inline modem selector** — choose your modem directly below the active mode, no popup or menu diving
- **Radio/CAT and user profile** — configurable from the dashboard itself
- **6 recent modes** — always ready to relaunch in one tap

### 📱 Desktop & Touch Mode

- **Dual UI mode** — Desktop mode for mouse/keyboard, Touch mode for 7" tablets and car-mount screens
- **Instant switching** — toggle between modes with no restart required, stored in `user.json`
- **Platform feature** — supported apps adapt automatically. et-repeater already includes a full Touch Mode card grid with slide-out filter drawer and live search. More apps to follow.

### 🖧 QtTerminal — Native Terminal (v2.3.2)

LiaisonOS introduced its own terminal app to host Paracon, Chattervox and LinBPQ — better control over modes that still need a terminal interface.

## ✨ What's New in 2.3.0

### 🛰️ GPS Sync & QtGpsSync

- **GPS Sync button** in the dashboard — sync system time in one tap from a Bluetooth Android device running the LiaisonGPS app, or from a serial GPS receiver (Kenwood TH-D74, TH-D75)
- **QtGpsSync rebuilt in C++** — connects over Bluetooth in two modes: *Sync* sets system time and Maidenhead grid square, *GPS* provides a continuous live feed

### 📡 Mercury HF Modem — Beta

Mercury v2 (HERMES/Rhizomatica, sponsored by ARDC) included as beta. Client apps connect via VARA protocol name — same client protocol, Mercury modem underneath.

## ✨ What's New in 2.2.7 (1)

### 🛰️ GPS — Redesigned, Event-Driven

- **Event-driven architecture** — The dashboard GPS engine is completely rebuilt on a Unix socket notification system. No more polling timer or flag file — state changes are instant and reliable
- **Visual GPS states** — The dashboard GPS indicator now shows green (active with fix), yellow (active, no data), and red (inactive), with a pulse blink on each GPS update

## ✨ What's New in 2.2.6

### 🛰️ Bluetooth GPS Sync

- **Sync from Android** — Install the LiaisonGPS app on any Android phone and sync your system clock and Maidenhead grid square via Bluetooth — no internet required
- **Sync from Kenwood radio** — Kenwood TH-D74 and TH-D75 radios broadcast NMEA frames via Bluetooth natively — no app required

### 📡 Bluetooth &amp; WiFi Save/Restore

- **Bluetooth pairings** — Paired devices are saved with USB persistence and restored automatically on next boot
- **WiFi credentials** — Known networks are saved and reconnect automatically after every boot

## ✨ What's New in 2.2.3

### 🏕️ Bug Fix — Overlay Scripts

A script error in v2.2.2 corrupted several overlay files (wrapper-rigctld.sh, wrapper-gpsd.sh, et-audio, et-log, radio audio profiles, and others), breaking rigctld, gpsd and et-supervisor on startup. All affected files have been restored.

## ✨ What's New in 2.2.2

### 🏕️ Pat Winlink — Updated to v1.0.0

New field logging application for Parks on the Air and Summits on the Air activations.

- **Updated to v1.0.0** — Latest upstream release of the Pat Winlink client

### 📡 QtTermTCP — BBS Session Cache

- **BBS session cache** — Sessions with packet BBS nodes are now cached locally by callsign using SQLite. Bulletin lists and message bodies are stored automatically during your session
- **Offline browsing** — Browse cached bulletins and read messages anytime via the BBS Cache dialog, even without a radio connection

---

## 📻 Key Features

| Feature | Description |
|---------|-------------|
| 🌐 **Bilingual** | French and English with language selection at first boot |
| 📧 **Pat-Winlink** | Email over RF with VARA HF/FM and ARDOP |
| 💬 **JS8Call / VarAC** | HF keyboard messaging and chat |
| 📡 **APRS (YAAC)** | Position tracking with SAR plugin for field evidence marking |
| 📟 **BBS / Packet** | LinBPQ server, QtTermTCP, Paracon clients |
| 🔭 **WSJT-X / fldigi** | FT8, FT4, PSK, RTTY, CW and more |
| 🏕️ **POTA/SOTA Logger** | Built-in field logger with ADIF export |
| 📻 **Repeater Directory** | Offline browser with RepeaterBook import and one-click radio programming |
| 🛰️ **GPS Tracking** | Real-time grid square updates with repeater distance refresh |
| 🗺️ **Offline Maps** | Navit navigation + MBTile server for offline mapping |
| 📖 **Offline Reference** | Kiwix with Wikipedia and encyclopedia ZIM files |
| 🔌 **24+ Radios** | Icom, Yaesu, Kenwood, Xiegu, Elecraft, QRP Labs and more |
| 💾 **USB Persistence** | Complete environment saved and restored across reboots |
| 🖥️ **Web Dashboard** | One-click mode launch with 16 operational modes |

---

## 📥 Quick Start

1. **Download** the ISO from [liaisonos.com/download](https://liaisonos.com/download)
2. **Write** to USB with [balenaEtcher](https://etcher.balena.io) or [Ventoy](https://ventoy.net)
3. **Boot** from USB — select your language (FR/EN)
4. **Configure** your callsign and radio
5. **Operate** — select a mode from the dashboard and you're on the air

> **Tip:** Use [Ventoy](https://ventoy.net) for multi-boot USB with a separate data partition for maps and Wikipedia files. See the [Ventoy guide](https://liaisonos.com/blog/ventoy-usb-setup.html) for the complete setup.

---

## 📻 Supported Radios

### USB Direct

| Vendor | Model | Notes |
|--------|-------|-------|
| BG2FX | FX-4CR | USB CAT + audio |
| Icom | IC-705, IC-7100, IC-7200, IC-7300, IC-9700 | USB CAT + audio |
| QRP Labs | QMX | USB CAT |
| Xiegu | X6100 | USB CAT + audio |
| Yaesu | FT-710, FT-891, FT-991A, FTX-1 | USB CAT + audio (varies) |

### Via DigiRig Interface

Elecraft KX-2, Lab599 TX-500MP, Xiegu G90, Yaesu FT-818ND, FT-857D, FT-897D, and any radio with DigiRig Mobile or Lite.

### Bluetooth KISS TNC

Kenwood TH-D74, Kenwood TH-D75, VGC VR-N76, BTECH UV-PRO

---

## 🏗️ Operational Modes

The dashboard provides **16 one-click operational modes:**

| Category | Modes |
|----------|-------|
| **Winlink** | VARA HF, VARA FM, Packet, ARDOP |
| **Chat** | JS8Call, VarAC, Fldigi, Chattervox, Chattervox BT |
| **BBS** | Paracon, QtTermTCP, BBS Server (LinBPQ) |
| **APRS** | YAAC Client, YAAC BT, APRS Digipeater |
| **Other** | FT8/FT4 (WSJT-X), Direwolf KISS TNC |

---

## 🔗 Links

| | |
|---|---|
| 💾 **ISO Downloads** | [liaisonos.com/download](https://liaisonos.com/download) |
| 🐙 **GitHub** | [LiaisonOS/debian](https://github.com/liaisonos/debian/) |
| 👤 **Maintainer** | [va2ops.ca](https://va2ops.ca) |
| 📧 **Contact** | <a href="/cdn-cgi/l/email-protection" class="__cf_email__" data-cfemail="c5acaba3aa85a0a8a6aaa8a8e8b1aaaaa9b6eba6a4">[email&#160;protected]</a> |

---

## 🙏 Acknowledgments

- **The Debian Ham Radio Team** — Maintaining excellent ham radio packages
- **José Alberto Nieto Ros (EA5HVK)** — VARA HF/FM modem development
- **Irad Deutsch (4Z1AC) and the VarAC Development Team** — VarAC
- **Andrew Pavlin (KA2DDO)** — YAAC (Yet Another APRS Client)
- **Martin Hebnes Pedersen (LA5NTA)** — Pat Winlink
- **John Wiseman (G8BPQ)** — linBPQ / QtTermTCP
- **Martin F N Cooper** — Paracon
- **David Freese (W1HKJ)** — fldigi
- **Joe Taylor (K1JT) and the WSJT Development Team** — WSJT-X

---

## 📄 License

LiaisonOS is licensed under the **[Microsoft Public License (Ms-PL)](https://opensource.org/licenses/MS-PL)**.
