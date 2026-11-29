#!/usr/bin/env bash
# Rebuild the eye-model training data on a Linux GPU server, exactly as on the
# Windows machine (same JSONL content, same exclude list, same split).
#
#   bash eyemodel/server_setup.sh <data dir>
#
# Downloads CUB-200-2011, PASCAL VOC2010 and PASCAL-Part by itself. Two files
# need your own account / terms acceptance, so put them in <data dir> first:
#   nabirds.tar.gz  (NABirds, Cornell Lab: accept the terms at dl.allaboutbirds.org/nabirds)
#   archive.zip     (Ningxia wild birds 2020-2021, the Kaggle copy)
# Safe to re-run: finished steps are skipped.
set -euo pipefail
D="$(realpath "${1:?usage: server_setup.sh <data dir>}")"
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${PYTHON:-python}"
mkdir -p "$D"/{dl,jsonl,cub,voc2010,pascal_part,nabirds,ningxia}
cd "$D"

need() { [ -f "$1" ] || { echo "missing $D/$1 -- $2"; exit 1; }; }
need nabirds.tar.gz "download NABirds yourself (terms) and put it here"
need archive.zip "upload the Ningxia archive.zip (or download it from Kaggle) and put it here"

get() {  # url file
  [ -f "dl/$2" ] && return
  echo "downloading $2"
  if command -v wget >/dev/null; then wget -q --show-progress -O "dl/$2.part" "$1"
  else curl -fL --progress-bar -o "dl/$2.part" "$1"; fi
  mv "dl/$2.part" "dl/$2"
}
get "https://data.caltech.edu/records/65de6-vp158/files/CUB_200_2011.tgz?download=1" CUB_200_2011.tgz
get "http://host.robots.ox.ac.uk/pascal/VOC/voc2010/VOCtrainval_03-May-2010.tar" VOCtrainval_03-May-2010.tar
get "http://roozbehm.info/pascal-parts/trainval.tar.gz" pascal_parts_trainval.tar.gz
echo "97eceeb196236b17998738112f37df78  dl/CUB_200_2011.tgz" | md5sum -c -

[ -d cub/CUB_200_2011 ] || tar -xzf dl/CUB_200_2011.tgz -C cub
[ -d voc2010/VOCdevkit ] || tar -xf dl/VOCtrainval_03-May-2010.tar -C voc2010
[ -d pascal_part/Annotations_Part ] || tar -xzf dl/pascal_parts_trainval.tar.gz -C pascal_part
[ -d nabirds/nabirds ] || tar -xzf nabirds.tar.gz -C nabirds
# Python's zipfile honours the archive's UTF-8 name flag (Chinese folder name)
[ -n "$(ls -A ningxia)" ] || "$PY" -I -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" archive.zip ningxia
NX="$(ls -d ningxia/2020-2021*)"

P="$HERE/prepare.py"
"$PY" -I "$P" cub     cub/CUB_200_2011 jsonl/cub.jsonl
"$PY" -I "$P" nabirds nabirds/nabirds jsonl/nabirds.jsonl
"$PY" -I "$P" ningxia "$NX" jsonl/ningxia.jsonl
"$PY" -I "$P" pascal  pascal_part/Annotations_Part voc2010/VOCdevkit/VOC2010/JPEGImages jsonl/pascal.jsonl
# Duplicate photos across datasets + 6 broken Ningxia files, found on Windows by
# dev/dedup_sources.py (results/dataset_duplicates.json). Copied, not recomputed,
# because image resizing can differ slightly between Pillow versions.
cp "$HERE/exclude.txt" jsonl/exclude.txt

# Must match the Windows build of 2026-11-26 (same files -> same bytes)
cat > jsonl/expected.sha256 <<'EOF'
b050eee5bdbba73c87914f2b759e43c9459600f888d59f9f6f30ca48c869f6e2  cub.jsonl
4c4f46cf73e98bc0c471b9b200af62d76a64dae0613edf404bb586797f4c9505  nabirds.jsonl
2d9c11e704ec56c0697f083e1f97c71d6324fdb2b66659b45f2517ea25cf5efd  ningxia.jsonl
1f7d2debe2944c43b49925923964b0a8e800bddfc7a15ccb2c25256484968710  pascal.jsonl
06ce8889421850253b195187cc1c9b927b76d79618d9fa3d8ce9bef1d0d7e23a  exclude.txt
EOF
(cd jsonl && sha256sum -c expected.sha256) && echo "DATA OK: identical to the Windows build"
