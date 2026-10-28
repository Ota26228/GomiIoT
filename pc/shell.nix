# PCサーバー(頭脳)の開発環境
#   使い方:  この pc/ フォルダで   nix-shell
#   その中で  python pc_server.py   で起動
{ pkgs ? import <nixpkgs> {} }:

pkgs.mkShell {
  buildInputs = [
    (pkgs.python3.withPackages (ps: with ps; [
      opencv4       # cv2（カメラ・画像処理）
      numpy
      ultralytics   # YOLOv8（人検出）
    ]))
  ];
}
