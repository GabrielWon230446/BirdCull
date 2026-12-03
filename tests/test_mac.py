"""What the Mac build needs that Windows does not: macOS's hidden files on photo cards and in folders,
ExifTool as a Perl script, the system language, and the Apple GPU check. All run on any system."""
import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from birdcull import device, exiftool, fetch, files, i18n, models


def touch(p: Path, data=b"x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def test_scan_skips_appledouble_and_finder_files(tmp_path):
    touch(tmp_path / "DSC_1.JPG")
    touch(tmp_path / "DSC_1.NEF")
    touch(tmp_path / "._DSC_1.JPG")   # macOS's resource fork beside each file on an exFAT / FAT card
    touch(tmp_path / "._DSC_1.NEF")
    touch(tmp_path / ".DS_Store")
    got = files.scan_jpgs(tmp_path)
    assert [(j.name, [c.name for c in comps]) for j, comps in got] == [("DSC_1.JPG", ["DSC_1.NEF"])]
    raw = files.scan_jpgs(tmp_path, source="raw")
    assert [(j.name, [c.name for c in comps]) for j, comps in raw] == [("DSC_1.NEF", ["DSC_1.JPG"])]


def test_folder_with_only_finder_files_counts_as_empty(tmp_path):
    touch(tmp_path / "a" / ".DS_Store")
    touch(tmp_path / "b" / "Thumbs.db")
    touch(tmp_path / "c" / ".DS_Store")
    touch(tmp_path / "c" / "DSC_2.JPG")
    (tmp_path / "d").mkdir()
    assert files.rmdir_if_empty(tmp_path / "a") and not (tmp_path / "a").exists()
    assert files.rmdir_if_empty(tmp_path / "b") and not (tmp_path / "b").exists()
    assert not files.rmdir_if_empty(tmp_path / "c") and (tmp_path / "c" / "DSC_2.JPG").exists()
    assert files.rmdir_if_empty(tmp_path / "d")


def test_undo_removes_a_trash_folder_finder_has_shown(tmp_path):
    root, cache = tmp_path / "shoot", tmp_path / "shoot" / ".birdcull"
    touch(root / "DSC_3.JPG")
    moves, errors = files.move_pairs(root, [("DSC_3.JPG", "_待删/DSC_3.JPG")], cache)
    assert moves and not errors
    touch(root / "_待删" / ".DS_Store")  # the user looked at it in the Finder
    restored, errors = files.undo_last(root, cache)
    assert restored == 1 and not errors
    assert (root / "DSC_3.JPG").exists() and not (root / "_待删").exists()


def test_perl_exiftool_runs_through_perl(tmp_path, monkeypatch):
    script = touch(tmp_path / "exiftool", b"#!/usr/bin/perl -w\nprint 1;\n")
    other = touch(tmp_path / "wrapper", b"#!/bin/sh\nexec perl x \"$@\"\n")
    monkeypatch.setattr(exiftool.os, "name", "posix")
    monkeypatch.setattr(exiftool.shutil, "which", lambda n: None)
    assert exiftool.command(script) == ["/usr/bin/perl", str(script)]
    assert exiftool.command(other) == [str(other)]
    monkeypatch.setattr(exiftool.os, "name", "nt")
    assert exiftool.command(script) == [str(script)]


def test_install_perl_exiftool_from_the_distribution(tmp_path, monkeypatch):
    tgz = tmp_path / "Image-ExifTool-13.50.tar.gz"
    with tarfile.open(tgz, "w:gz") as tf:
        for name, data in (("exiftool", b"#!/usr/bin/perl\n"), ("lib/Image/ExifTool.pm", b"1;\n"),
                           ("README", b"same terms as Perl\n"), ("t/test.t", b"tests\n"), ("../evil", b"no")):
            info = tarfile.TarInfo(("Image-ExifTool-13.50/" + name) if name != "../evil" else name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    monkeypatch.setattr(fetch, "EXIFTOOL_DIR", tmp_path / "exiftool")
    assert fetch._install_perl_exiftool(tgz, "13.50", lambda s: None)
    got = sorted(p.relative_to(tmp_path / "exiftool").as_posix() for p in (tmp_path / "exiftool").rglob("*") if p.is_file())
    assert got == ["README", "exiftool", "lib/Image/ExifTool.pm"]
    assert not (tmp_path / "evil").exists()
    if os.name != "nt":
        assert os.access(tmp_path / "exiftool" / "exiftool", os.X_OK)


@pytest.mark.parametrize("out, want", [
    ('(\n    "zh-Hans-CN",\n    "en-CN"\n)\n', "zh"),
    ('(\n    "en-GB",\n    "zh-Hans-GB"\n)\n', "en"),
    ("(\n    en,\n    ja\n)\n", "en"),
])
def test_mac_language_is_the_first_preferred_one(monkeypatch, out, want):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=out))
    assert i18n.system_lang() == want


@pytest.fixture
def fresh_backend(monkeypatch):
    monkeypatch.setattr(device, "_BACKEND", None)
    monkeypatch.setattr(device, "_DEVICE", None)
    monkeypatch.setattr(models, "_CHOSEN", {})
    monkeypatch.delenv("BIRDCULL_DEVICE", raising=False)
    monkeypatch.setattr(device.torch.cuda, "is_available", lambda: False)
    monkeypatch.setattr(device.torch.backends.mps, "is_available", lambda: True)
    monkeypatch.setattr(models, "find_model_dir", lambda d=None: Path("models"))


def test_apple_gpu_used_when_it_agrees_with_the_cpu(fresh_backend, monkeypatch):
    monkeypatch.setattr(models, "mps_check", lambda w: None)
    b = models.choose_backend()
    assert b.kind == "mps" and b.torch_device.type == "mps"


def test_apple_gpu_that_disagrees_falls_back_to_the_cpu(fresh_backend, monkeypatch):
    monkeypatch.setattr(models, "mps_check", lambda w: "differs from the CPU (max 0.5 of 1.0)")
    b = models.choose_backend()
    assert b.kind == "cpu" and b.notes[-1].startswith("Apple GPU: differs")


def test_apple_gpu_that_fails_falls_back_to_the_cpu(fresh_backend, monkeypatch):
    def boom(w):
        raise RuntimeError("MPS backend out of memory")
    monkeypatch.setattr(models, "mps_check", boom)
    b = models.choose_backend()
    assert b.kind == "cpu" and "out of memory" in b.notes[-1]


def test_forced_cpu_skips_the_apple_gpu(fresh_backend, monkeypatch):
    monkeypatch.setenv("BIRDCULL_DEVICE", "cpu")
    monkeypatch.setattr(models, "mps_check", lambda w: pytest.fail("checked although the CPU was asked for"))
    assert models.choose_backend().kind == "cpu"


def test_mac_keyboard_names(monkeypatch):
    monkeypatch.setattr(i18n, "_MAC", True)
    monkeypatch.setattr(i18n, "LANG", "en")
    assert i18n.tr("回车") == "Return"
    assert i18n.tr("保留 · 回车") == "Keep · Return"
    assert i18n.tr("Enter") == "Return"  # a key cap label, the same in both languages
    assert i18n.tr("输入名录中的鸟种（中文或英文名）：这些照片{x}", x="…").startswith("Enter a species")
    assert i18n.tr("进入{g}", g="X") == "Entering X"
    monkeypatch.setattr(i18n, "LANG", "zh")
    assert i18n.tr("Enter") == "Return" and i18n.tr("回车") == "回车"
