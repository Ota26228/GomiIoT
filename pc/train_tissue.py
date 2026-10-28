#!/usr/bin/env python3
"""ティッシュ分類モデルの学習。
  trash_dataset/{train,val}/{tissue,other}/*.jpg を学習し、
  学習後に成果物(best.pt)を pc/tissue_model.pt へコピーする。
  pc_server.py は tissue_model.pt を自動で読む（tissue→受け取り / それ以外→NO）。

実行:  nix-shell --run "python train_tissue.py"
"""
import shutil
from ultralytics import YOLO

DEST = "tissue_model.pt"   # pc_server が読む固定パス

if __name__ == "__main__":
    model = YOLO("yolov8n-cls.pt")   # 軽量な分類モデル（初回だけ自動DL・要ネット）
    results = model.train(data="trash_dataset", epochs=20, imgsz=224)
    # ultralyticsは runs/classify/train(-N) に自動保存しパスが毎回ズレるので、
    # 学習器が知っている save_dir から best.pt を固定パスへコピーして迷子を防ぐ。
    best = f"{model.trainer.save_dir}/weights/best.pt"
    shutil.copy(best, DEST)
    print(f"学習完了 → {DEST} に保存（元: {best}）")
