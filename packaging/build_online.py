"""Build the download parts of the online installer (installer.iss compiled with /DOnline).

The PyInstaller folder is split in two:
  - PyTorch (_internal/torch, 4.6 GB of 5.5 GB) is not hosted by us: the installer downloads the official PyTorch
    wheel (from download.pytorch.org, or its Aliyun mirror in China) and unpacks it into _internal. Every bundled
    torch file must be byte-identical in that wheel (checked here by size and CRC-32), otherwise this script stops.
  - the ONNX exports of the models (_internal/models/onnx, 0.47 GB, for AMD / Intel GPUs through DirectML) go into a
    part of their own, BirdCull-<version>-onnx.zip, downloaded only with the "AMD or Intel graphics (DirectML)" choice:
    with the NVIDIA choice PyTorch runs the models on CUDA and the ONNX files would never be used.
  - everything else is packed into zip parts of about --part-mb MB (unpacked), to be put on the GitHub release.
Machines without an NVIDIA GPU get the CPU wheels of torch and torchvision instead (torchvision's compiled ops
need CUDA DLLs in its GPU build).

Every archive larger than --chunk-mb MiB is uploaded in pieces (<archive>.001, .002, ...), each with its own SHA-256;
the installer downloads them one by one and joins them before unpacking (JoinPieces in installer.iss). Inno's
downloader keeps whatever arrived when a connection ends early - common from mainland China to GitHub - and then only
reports a wrong checksum, and it cannot resume: with small pieces a dropped connection costs one piece, not a part.

Writes into <out>: the parts (or their pieces), release_files.txt (the files to upload), payload_files.iss
([Files] lines) and payload_code.iss (Pascal: AddPayloads).
Item kinds in payload_code.iss: 'app' always, 'gpu' with the NVIDIA choice, 'cpu' and 'dml' with the other one.

usage: python packaging/build_online.py <dist\\BirdCull> <out folder> [--part-mb 250] [--chunk-mb 20] [--jobs 4]
Needs network access only to read the wheels' zip directories (HTTP range requests) and their SHA-256 from the
PyTorch index; nothing large is downloaded.
"""
import argparse
import hashlib
import io
import re
import sys
import urllib.request
import zipfile
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

TORCH = "2.7.1"
TORCHVISION = "0.22.1"
PY = "cp39-cp39-win_amd64"
WHEELS = {  # kind: (channel, package, version) -- the GPU wheel must be the one the exe was built with
    "gpu": [("cu128", "torch", f"{TORCH}+cu128")],
    "cpu": [("cpu", "torch", f"{TORCH}+cpu"), ("cpu", "torchvision", f"{TORCHVISION}+cpu")],
}
ONNX_DIR = "_internal/models/onnx/"  # models\onnx in the source tree (BirdCull.spec)
PYTORCH = "https://download.pytorch.org/whl/{chan}/{file_url}"
ALIYUN = "https://mirrors.aliyun.com/pytorch-wheels/{chan}/{file}"
UA = {"User-Agent": "BirdCull-build"}


class HttpFile(io.RawIOBase):
    """Seekable view of a remote file over HTTP Range requests (enough for zipfile to read the directory)."""
    BLOCK = 1 << 20

    def __init__(self, url):
        self.url, self.pos, self.cache = url, 0, {}
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers=UA), timeout=60) as r:
            self.size = int(r.headers["Content-Length"])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def read(self, n=-1):
        n = self.size - self.pos if n is None or n < 0 else n
        out = bytearray()
        while n > 0 and self.pos < self.size:
            i, o = divmod(self.pos, self.BLOCK)
            if i not in self.cache:
                a, b = i * self.BLOCK, min(self.size, (i + 1) * self.BLOCK) - 1
                req = urllib.request.Request(self.url, headers={**UA, "Range": f"bytes={a}-{b}"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    self.cache[i] = r.read()
            chunk = self.cache[i][o:o + n]
            out += chunk
            self.pos += len(chunk)
            n -= len(chunk)
        return bytes(out)

    def readinto(self, b):
        d = self.read(len(b))
        b[:len(d)] = d
        return len(d)


def wheel_info(chan, pkg, version):
    file = f"{pkg}-{version}-{PY}.whl"
    file_url = file.replace("+", "%2B")
    index = urllib.request.urlopen(urllib.request.Request(f"https://download.pytorch.org/whl/{chan}/{pkg}/", headers=UA),
                                   timeout=60).read().decode()
    m = re.search(re.escape(file_url) + r"#sha256=([0-9a-f]{64})", index)
    if not m:
        sys.exit(f"no SHA-256 for {file} in the PyTorch index")
    url = PYTORCH.format(chan=chan, file_url=file_url)
    hf = HttpFile(url)
    z = zipfile.ZipFile(hf)
    infos = {i.filename: (i.file_size, i.CRC) for i in z.infolist() if not i.is_dir()}
    return {"file": file, "sha": m.group(1), "size": hf.size, "unpacked": sum(s for s, _ in infos.values()),
            "urls": [url, ALIYUN.format(chan=chan, file=file)], "infos": infos}


def crc32(p):
    c = 0
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            c = zlib.crc32(chunk, c)
    return c & 0xFFFFFFFF


def pack(args):
    """One zip part (LZMA): returns (name, download size, unpacked size, sha256)."""
    out, name, root, files = args
    path = Path(out) / name
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_LZMA, allowZip64=True) as z:
        for rel in files:
            z.write(Path(root) / rel, rel)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return name, path.stat().st_size, sum((Path(root) / r).stat().st_size for r in files), h.hexdigest()


def split(path, chunk):
    """Cut an archive larger than `chunk` bytes into <name>.001, .002, ... and delete it; returns
    [(piece name, size, sha256)], or None when the archive is small enough to download whole."""
    path = Path(path)
    if path.stat().st_size <= chunk:
        return None
    pieces = []
    with open(path, "rb") as f:
        for i, data in enumerate(iter(lambda: f.read(chunk), b""), 1):
            name = f"{path.name}.{i:03d}"
            (path.parent / name).write_bytes(data)
            pieces.append((name, len(data), hashlib.sha256(data).hexdigest()))
    path.unlink()
    return pieces


def pas(s):
    return "'" + s.replace("'", "''") + "'"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dist")
    ap.add_argument("out")
    ap.add_argument("--version", default=None, help="file name prefix, default: VERSION in the source")
    ap.add_argument("--part-mb", type=int, default=250)
    ap.add_argument("--chunk-mb", type=int, default=20, help="largest download piece, MiB")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    root, out = Path(a.dist), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    version = a.version or re.search(r'VERSION = "([^"]+)"', (Path(__file__).resolve().parent.parent / "birdcull" / "gui" /
                                                           "app.py").read_text(encoding="utf-8")).group(1)

    wheels = {kind: [wheel_info(*w) for w in ws] for kind, ws in WHEELS.items()}
    gpu = wheels["gpu"][0]["infos"]
    files, onnx, torch_files = [], [], 0
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if rel.startswith("_internal/torch/"):
            want = gpu.get(rel[len("_internal/"):])
            if want is None or want != (p.stat().st_size, crc32(p)):
                sys.exit(f"{rel} is not identical in {wheels['gpu'][0]['file']}: the exe was built with another torch")
            torch_files += 1
        elif rel.startswith(ONNX_DIR):
            onnx.append(rel)
        else:
            files.append(rel)
    print(f"{torch_files} torch files identical in {wheels['gpu'][0]['file']}; {len(files)} files to pack, "
          f"{len(onnx)} ONNX files for DirectML")
    if not any(r.endswith(".onnx") for r in onnx):
        print(f"WARNING: no {ONNX_DIR}*.onnx in the build: AMD / Intel GPUs will not be used (tools/export_onnx.py)")

    limit, parts, cur, size = a.part_mb * 1024 * 1024, [], [], 0
    for rel in files:
        s = (root / rel).stat().st_size
        if cur and size + s > limit:
            parts.append(cur)
            cur, size = [], 0
        cur.append(rel)
        size += s
    parts.append(cur)
    jobs = [(str(out), f"BirdCull-{version}-part{i + 1}.zip", str(root), fs) for i, fs in enumerate(parts)]
    kinds = ["app"] * len(jobs)
    if onnx:
        jobs.append((str(out), f"BirdCull-{version}-onnx.zip", str(root), onnx))
        kinds.append("dml")
    with ProcessPoolExecutor(a.jobs) as ex:
        packed = list(ex.map(pack, jobs))

    lines = ["; generated by packaging/build_online.py -- do not edit",
             "; BirdCull's own files, from the release (unpacked into {app}); the ONNX part only without the NVIDIA "
             "choice"]
    code = ["{ generated by packaging/build_online.py -- do not edit }", "procedure AddPayloads;", "begin"]
    release = []
    for (name, dl, unpacked, sha), kind in zip(packed, kinds):
        pieces = split(out / name, a.chunk_mb * 1024 * 1024)
        print(f"  {name}: {dl / 1e6:.0f} MB download" + (f" in {len(pieces)} pieces" if pieces else "")
              + f", {unpacked / 1e6:.0f} MB unpacked ({kind})")
        check = "Check: not UseGpu; " if kind == "dml" else ""
        lines.append(f'Source: "{{tmp}}\\{name}"; DestDir: "{{app}}"; ExternalSize: {unpacked}; {check}'
                     f'Flags: external extractarchive recursesubdirs createallsubdirs ignoreversion')
        if pieces:  # downloaded piece by piece, then joined into {tmp}\<name>
            for pname, psize, psha in pieces:
                code.append(f"  AddItem({pas(pname)}, {pas(psha)}, {psize}, PartsBase + {pas(pname)}, '', '{kind}', "
                            f"{pas(name)});")
                release.append(pname)
        else:
            code.append(f"  AddItem({pas(name)}, {pas(sha)}, {dl}, PartsBase + {pas(name)}, '', '{kind}', '');")
            release.append(name)
    lines.append("; PyTorch from its official wheels (unpacked into {app}\\_internal, after the parts: the CPU "
                 "torchvision replaces the GPU one)")
    for kind, ws in wheels.items():
        check = "UseGpu" if kind == "gpu" else "not UseGpu"
        for w in ws:
            print(f"  {w['file']}: {w['size'] / 1e6:.0f} MB download, {w['unpacked'] / 1e6:.0f} MB unpacked ({kind})")
            lines.append(f'Source: "{{tmp}}\\{w["file"]}"; DestDir: "{{app}}\\_internal"; ExternalSize: {w["unpacked"]}; '
                         f'Check: {check}; Flags: external extractarchive recursesubdirs createallsubdirs ignoreversion')
            code.append(f"  AddItem({pas(w['file'])}, {pas(w['sha'])}, {w['size']}, {pas(w['urls'][0])}, "
                        f"{pas(w['urls'][1])}, '{kind}', '');")
    code.append("end;")
    with open(out / "release_files.txt", "w", encoding="utf-8", newline="\n") as f:  # no \r: read by shell loops
        f.write("\n".join(release) + "\n")
    (out / "payload_files.iss").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    (out / "payload_code.iss").write_text("\n".join(code) + "\n", encoding="utf-8-sig")
    app = sum(p[1] for p, k in zip(packed, kinds) if k == "app")
    dml = sum(p[1] for p, k in zip(packed, kinds) if k == "dml")
    print(f"parts: {(app + dml) / 1e6:.0f} MB in {len(release)} files (release_files.txt) for the release v{version}; "
          f"downloads per install: NVIDIA {(app + wheels['gpu'][0]['size']) / 1e9:.2f} GB, "
          f"AMD / Intel {(app + dml + sum(w['size'] for w in wheels['cpu'])) / 1e9:.2f} GB")


if __name__ == "__main__":
    main()
