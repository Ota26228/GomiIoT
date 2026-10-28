# NixOS で Arduino IDE を動かすための FHS 環境
#
#   なぜ必要か:
#     Arduino IDE で「ボードマネージャから ESP32 を追加」すると、
#     ダウンロードされるコンパイラ(gcc)や esptool は“普通のLinux用バイナリ”で、
#     NixOS ではそのままだと動かない（動的リンカが見つからない）。
#     → FHS 環境(/lib などが普通のLinux構成になる箱)で包めば動く。
#
#   使い方:
#     nix-build firmware/arduino-fhs.nix -o firmware/.arduino-ide
#     ./firmware/.arduino-ide/bin/arduino-ide
#   （初回は arduino-ide のダウンロードで少し時間がかかる）
#
{ pkgs ? import <nixpkgs> {} }:

pkgs.buildFHSEnv {
  name = "arduino-ide";
  targetPkgs = pkgs: with pkgs; [
    arduino-ide
    # 落としてくる ESP32 ツールチェーン / esptool が必要とするもの
    zlib
    glib
    ncurses
    stdenv.cc.cc.lib
    (python3.withPackages (ps: with ps; [ pyserial ]))  # core2.0のesptool.pyがserialを要求
    libusb1
    # USBシリアル(libudev) と小物
    systemd
    which
    coreutils
    util-linux
  ];
  # NODE_OPTIONS でJSヒープ上限を拡大（IDEのメモリ不足クラッシュ対策）
  runScript = ''env NODE_OPTIONS="--max-old-space-size=8192" arduino-ide'';
}
