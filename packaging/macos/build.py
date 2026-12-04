"""Assemble an offline, ad-hoc signed Apple Silicon app and its read-only disk image."""
import argparse
from pathlib import Path
import platform
import plistlib
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from desktop_build import digest, fetch_inputs, install_product, run

REPO = HERE.parents[1]
NAME = "Yemu-0.6.3-pilot.1-macos-arm64"


def build(cache, out, work):
    locked = fetch_inputs(HERE / "inputs.json", cache)
    image = work / "image"
    app = image / "Yemu.app"
    contents = app / "Contents"
    resources = contents / "Resources"
    for directory in [contents / "MacOS", *(resources / item for item in ("bin", "examples", "notices", "chromium"))]:
        directory.mkdir(parents=True)
    (resources / ".officecli-desktop-macos-arm64").write_text(NAME + "\n")
    info = {
        "CFBundleIdentifier": "io.github.hqy2435662352.Yemu", "CFBundleExecutable": "Yemu",
        "CFBundleName": "页幕", "CFBundleDisplayName": "页幕", "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "0.6.3", "CFBundleVersion": "1", "CFBundleIconFile": "Yemu.icns",
        "LSMinimumSystemVersion": "15.0", "NSHighResolutionCapable": True, "CFBundleDevelopmentRegion": "zh_CN",
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "CFBundleDocumentTypes": [{"CFBundleTypeName": "HTML 幻灯片", "CFBundleTypeRole": "Editor",
                                   "LSHandlerRank": "Alternate", "LSItemContentTypes": ["public.html"]}],
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    run("xcrun", "swiftc", "-swift-version", "5", "-O", "-target", "arm64-apple-macos15.0",
        HERE / "Editor.swift", HERE / "main.swift", "-o", contents / "MacOS/Yemu")
    iconset = work / "Yemu.iconset"
    iconset.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            pixels = str(size * scale)
            name = f"icon_{size}x{size}" + ("@2x" if scale == 2 else "") + ".png"
            run("sips", "-z", pixels, pixels, REPO / "branding/yemu-html-master.png",
                "--out", iconset / name, capture_output=True)
    run("iconutil", "-c", "icns", iconset, "-o", resources / "Yemu.icns")

    shutil.copy(HERE.parent / "ubuntu/engine.py", resources)
    run("tar", "-xf", cache / "python.tar.gz", "-C", resources)
    run("tar", "-xf", cache / "python-notices.tar.zst", "-C", work, "python/licenses", "python/PYTHON.json")
    notices = resources / "notices"
    shutil.move(work / "python/licenses", notices / "CPython-dependencies")
    shutil.move(work / "python/PYTHON.json", notices / "CPython-build.json")
    run("tar", "-xf", cache / "node.tar.gz", "-C", work,
        "node-v22.23.5-darwin-arm64/bin/node", "node-v22.23.5-darwin-arm64/LICENSE")
    shutil.move(work / "node-v22.23.5-darwin-arm64/bin/node", resources / "bin/node")
    shutil.move(work / "node-v22.23.5-darwin-arm64/LICENSE", notices / "Node-LICENSE")
    shutil.copyfile(cache / "officecli-mac-arm64", resources / "bin/officecli")
    (resources / "bin/officecli").chmod(0o755)
    run("ditto", "-x", "-k", cache / "chrome-mac.zip", work / "browser")
    browser = resources / "chromium/Chromium.app"
    shutil.move(work / "browser/chrome-mac/Chromium.app", browser)
    # Chromium locates its framework relative to argv[0] on macOS.
    launcher = resources / "bin/chromium"
    launcher.write_text('#!/bin/sh\nexec "${0%/*}/../chromium/Chromium.app/Contents/MacOS/Chromium" "$@"\n')
    launcher.chmod(0o755)
    for filename in ("officecli-LICENSE", "chromium-LICENSE"):
        shutil.copyfile(cache / filename, notices / filename)
    shutil.copyfile(HERE / "inputs.json", notices / "upstream-inputs.json")
    shutil.copyfile(REPO / "LICENSE", notices / "Product-LICENSE")

    wheels = work / "product"
    run(sys.executable, "-m", "pip", "wheel", "--no-deps", "--wheel-dir", wheels, REPO)
    wheel, = wheels.glob("*.whl")
    install_product(resources, wheel, cache, locked)
    python = resources / "python/bin/python3"
    for binary in (contents / "MacOS/Yemu", python, resources / "bin/node", resources / "bin/officecli",
                   browser / "Contents/MacOS/Chromium", resources / "python/lib/python3.12/site-packages/playwright/driver/node"):
        run("lipo", binary, "-verify_arch", "arm64")
    run("ditto", "-x", "-k", cache / "chromium-notices.zip", work / "credits")
    chrome, = (work / "credits").glob("*/*.app/Contents/MacOS/Google Chrome for Testing")
    run(python, "-I", "-B", HERE.parent / "ubuntu/credits.py", chrome, notices / "Chromium-credits.txt")
    run("codesign", "--force", "--sign", "-", "--timestamp=none", app)
    run("codesign", "--verify", "--strict", app)
    shutil.copytree(resources / "examples", image / "样稿")
    shutil.copyfile(HERE / "使用说明.txt", image / "使用说明.txt")
    (image / "Applications").symlink_to("/Applications")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as stage:
        dmg = Path(stage) / (NAME + ".dmg")
        run("hdiutil", "create", "-quiet", "-volname", "页幕 Yemu", "-fs", "HFS+", "-format", "UDZO",
            "-imagekey", "zlib-level=3", "-srcfolder", image, dmg)
        checksum = Path(stage) / (NAME + ".sha256")
        checksum.write_text(f"{digest(dmg)}  {dmg.name}\n")
        dmg.replace(out / dmg.name)
        checksum.replace(out / checksum.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path.home() / "Library/Caches/yemu-macos-build")
    parser.add_argument("--output", type=Path, default=REPO / "dist/desktop")
    args = parser.parse_args()
    if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        parser.error("Build this package on an Apple Silicon Mac.")
    with tempfile.TemporaryDirectory(prefix="yemu-macos-") as temp:
        build(args.cache.resolve(), args.output.resolve(), Path(temp))
