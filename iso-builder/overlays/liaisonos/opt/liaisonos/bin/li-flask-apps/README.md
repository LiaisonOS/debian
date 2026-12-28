# LiaisonOS Flask Apps with PyWebView

Author: Sylvain Deguire (VA2OPS)
Date: January 2026

## Apps Included

| App | Port | Description |
|-----|------|-------------|
| **li-firstboot** | 5051 | Setup wizard |
| **li-radio-config** | 5057 | Radio configuration editor |
| **li-repeater** | 5058 | Repeater directory |
| **li-logger** | 5059 | Field logger |
| **et-tile-downloader** | 5056 | Map tile downloader (popup from et-predict) |
| **li-menu-editor** | 5063 | Dashboard Modes editor |

_(Full port registry for all LiaisonOS Flask apps — including li-automation-editor and li-theme-selector, which live outside this folder — is in `conf/flask-ports.md`.)_

## Requirements

```bash
sudo apt install python3-flask python3-webview
```

## Running

Each app opens in a native PyWebView window by default:

```bash
python3 et-mode.py              # Native window (default)
python3 et-mode.py --browser    # Open in web browser
python3 et-mode.py --no-browser # Server only (debugging)
```

### li-firstboot specific:
```bash
python3 li-firstboot.py --force  # Re-run even if completed
```

## Window Sizes

| App | Default Size | Min Size |
|-----|--------------|----------|
| li-firstboot | 520x800 | 420x600 |
| li-radio-config | 560x750 | 450x500 |

## File Structure

```
li-flask-apps/
├── README.md
├── li-firstboot/        (5051 — setup wizard)
├── li-radio-config/     (5057 — radio configuration editor)
├── li-repeater/         (5058 — repeater directory)
├── li-logger/           (5059 — field logger)
├── et-tile-downloader/  (5056 — map tile downloader)
└── li-menu-editor/      (5063 — dashboard modes editor)
    ├── li-menu-editor.py
    ├── static/css/
    └── templates/
```

## 73 de VA2OPS!
