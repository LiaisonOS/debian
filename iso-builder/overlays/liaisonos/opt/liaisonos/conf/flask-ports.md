# LiaisonOS Flask app ports

Localhost-only (127.0.0.1) Flask + pywebview apps. One port each; most launch
on demand. **Avoid 5060/5061** — WebKit/browsers block them (SIP/SIPS) and the
page renders blank.

| Port | App                 | Script / location                                  | Notes |
|------|---------------------|----------------------------------------------------|-------|
| 5051 | li-firstboot        | li-flask-apps/li-firstboot/li-firstboot.py         | Setup Wizard (by convention) |
| 5052 | _(free)_            | —                                                  | was et-radio (removed) |
| 5053 | _(free)_            | —                                                  | was et-synching (removed; GPS sync is QtGpsSync now) |
| 5054 | et-user             | bin/et-user/                                        | user config helper |
| 5055 | li-automation-editor| bin/li-automation-editor/li-automation-editor.py   | |
| 5056 | et-tile-downloader  | li-flask-apps/et-tile-downloader/                  | popup from et-predict-app |
| 5057 | li-radio-config     | li-flask-apps/li-radio-config/li-radio-config.py   | (rigctld uses 4532 separately) |
| 5058 | li-repeater         | li-flask-apps/li-repeater/li-repeater.py           | Repeater directory |
| 5059 | li-logger           | li-flask-apps/li-logger/li-logger.py               | Field Logger |
| 5060 | _(reserved/avoid)_  | —                                                  | SIP — WebKit blocks |
| 5061 | _(reserved/avoid)_  | —                                                  | SIPS — WebKit blocks |
| 5062 | li-theme-selector   | bin/li-theme-selector/li-theme-selector.py         | LiaisonOS Theme |
| 5063 | li-menu-editor      | li-flask-apps/li-menu-editor/li-menu-editor.py     | LiaisonOS Dashboard Modes (moved off 5058 to clear a clash with li-repeater) |
