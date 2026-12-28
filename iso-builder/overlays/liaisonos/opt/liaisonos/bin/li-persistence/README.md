# LiaisonOS 2.0 Persistence System

**"Plug and Communicate"**

This module provides USB-based configuration persistence for LiaisonOS,
enabling users to boot any computer and have their settings automatically
restored.

## Features

- **Automatic detection** of LiaisonOS USB drives
- **Config persistence** - Save/restore all app configs (JS8Call, Pat, Fldigi, etc.)
- **Winlink mailbox** persistence
- **Ready Kit support** - Pre-loaded maps and Wikipedia
- **Bilingual** - French/English support

## Directory Structure

```
/opt/liaisonos/bin/li-persistence/
├── li-persistence              # Main wrapper script (subcommand interface)
├── li-persistence-detect       # Find emcomm-data on USB
├── li-persistence-init         # Initialize new USB for persistence
├── li-persistence-save         # Save configs to USB
├── li-persistence-restore      # Restore configs from USB
├── li-mount-usb-data           # Symlink maps/wikipedia from USB
├── persistence-mapping.json    # Config file mapping
└── persistence.py              # Python module for li-firstboot integration
```

## USB Drive Structure

```
VENTOY USB (64GB)
├── liaisonos-2.0.iso
│
├── emcomm-data/              ◄── Persistence directory
│   ├── user.json             # User identity (callsign, grid)
│   ├── manifest.json         # Metadata
│   ├── configs/              # App configurations
│   │   ├── pat/
│   │   ├── js8call/
│   │   ├── wsjtx/
│   │   └── ...
│   ├── mailbox/              # Winlink messages
│   └── backups/              # Auto-backups
│
├── maps/                     # Pre-loaded maps (Ready Kit)
│   ├── mbtiles/
│   └── navit/
│
├── wikipedia/                # Pre-loaded ZIM files
│
└── docs/                     # Reference documentation
```

## Usage

### Command Line

```bash
# Detect persistence
li-persistence detect

# Show status
li-persistence status

# Save all configs to USB
li-persistence save

# Restore configs from USB
li-persistence restore

# Initialize new USB
li-persistence init /media/user/MYUSB

# Mount pre-loaded data (maps, wikipedia)
li-persistence mount
```

### Python Integration (for li-firstboot.py)

```python
import sys
sys.path.insert(0, '/opt/liaisonos/bin/li-persistence')
from persistence import PersistenceManager

pm = PersistenceManager()
if pm.detect():
    callsign = pm.get_callsign()
    print(f"Welcome back {callsign}!")
    
    # Restore user config
    pm.restore_user_config(Path.home() / ".config/liaisonos/user.json")
```

## Boot Flow

```
Boot LiaisonOS Live
         │
         ▼
  li-mount-usb-data    ──► Symlinks maps, wikipedia (no RAM copy!)
         │
         ▼
  li-firstboot.py
         │
    ┌────┴────┐
    │         │
    ▼         ▼
 Config    No Config
 Found?    Found?
    │         │
    ▼         ▼
"Welcome    Run
 back!"     wizard
    │         │
    └────┬────┘
         │
         ▼
   Ready to Communicate!
```

## License

Part of LiaisonOS Debian Edition
https://liaisonos.com

73 de VA2OPS
