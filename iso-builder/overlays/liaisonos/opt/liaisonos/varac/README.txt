VarAC 17.1.7 (Rust) - Linux test build for Intel/AMD PCs (x86_64), 20261125 (c2b242e)
For Ubuntu 20.04 and newer, Debian 11 and newer, Mint 20 and newer, 64-bit, with a desktop.
Which kit? Run  uname -m  : x86_64 = this kit; aarch64 = the linux-arm64-raspberrypi kit.

How to run
1. Unzip into your home folder, which gives ~/VarAC (not a synced folder: VarAC keeps
   its database and logs next to the program).
2. In a terminal:  cd ~/VarAC && ./VarAC
3. CAT over a USB cable:  sudo usermod -aG dialout $USER  then log out and in.
4. VARA runs under Wine: in Settings, point to VARA.exe and VarAC starts it with wine.
5. If it stops at start with a graphics (wgpu) error:  ICED_BACKEND=tiny-skia ./VarAC
6. Hebrew, Arabic, CJK and emoji text:
   sudo apt install fonts-noto-core fonts-noto-cjk fonts-noto-color-emoji

License.txt holds VarAC's Terms of Use and Privacy Policy.
Keep the other files next to the program: VarAC_cat_commands.ini (the radios), VarAC_UI_languages.ini
(the languages), VarAC_templates.ini (the VMail forms) and THIRD-PARTY-LICENSES.txt.

Found a bug? Send VarAC.log from the program's folder, a screenshot, and what you did just before.
