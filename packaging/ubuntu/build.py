"""Build the self-contained Ubuntu AMD64 pilot from checked upstream inputs."""
import argparse
from pathlib import Path
import platform
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from desktop_build import digest, fetch_inputs, install_product, run

REPO = HERE.parents[1]
NAME = "Yemu-0.6.3-pilot.12-ubuntu26.04-amd64"


def assemble(cache, out, tmp):
    locked = fetch_inputs(HERE / "inputs.json", cache)
    app = tmp / NAME
    app.mkdir()
    for name in ("bin", "fonts", "examples", "notices"):
        (app / name).mkdir()
    for name in ("window.py", "engine.py", "fonts.conf", "使用说明.txt"):
        shutil.copyfile(HERE / name, app / name)
    shutil.copyfile(REPO / "branding/yemu-html-256.png", app / "yemu.png")
    shutil.copyfile(REPO / "LICENSE", app / "notices/Product-LICENSE")
    shutil.copyfile(HERE / "inputs.json", app / "notices/upstream-inputs.json")
    (app / ".officecli-desktop-ubuntu-amd64").write_text(NAME + "\n")
    run("cc", "-Wall", "-Wextra", "-Werror", "-O2", HERE / "launcher.c", "-o", app / "Yemu")
    run("tar", "-xf", cache / "python.tar.gz", "-C", app)
    run("unzip", "-q", cache / "chrome-linux.zip", "-d", tmp)
    (tmp / "chrome-linux").rename(app / "chromium")
    (app / "bin/chromium").symlink_to("../chromium/chrome")
    run("tar", "-xf", cache / "node.tar.xz", "-C", tmp,
        "node-v22.23.5-linux-x64/bin/node", "node-v22.23.5-linux-x64/LICENSE")
    shutil.move(tmp / "node-v22.23.5-linux-x64/bin/node", app / "bin/node")
    shutil.move(tmp / "node-v22.23.5-linux-x64/LICENSE", app / "notices/Node-LICENSE")
    shutil.copyfile(cache / "officecli-linux-x64", app / "bin/officecli")
    (app / "bin/officecli").chmod(0o755)
    for name in ("chromium-LICENSE", "officecli-LICENSE"):
        shutil.copyfile(cache / name, app / "notices" / name)
    run("tar", "-xf", cache / "python-notices.tar.zst", "-C", tmp, "python/licenses", "python/PYTHON.json")
    shutil.move(tmp / "python/licenses", app / "notices/CPython-dependencies")
    shutil.move(tmp / "python/PYTHON.json", app / "notices/CPython-build.json")
    run("dpkg-deb", "-x", cache / "fonts.deb", tmp / "font-package")
    font_share = tmp / "font-package/usr/share"
    for weight in ("Regular", "Bold"):
        shutil.copyfile(font_share / f"fonts/opentype/noto/NotoSansCJK-{weight}.ttc",
                        app / f"fonts/NotoSansCJK-{weight}.ttc")
    shutil.copyfile(font_share / "doc/fonts-noto-cjk/copyright", app / "notices/Noto-CJK-copyright")

    run("uv", "build", "--wheel", "--out-dir", tmp / "product", cwd=REPO)
    wheel, = (tmp / "product").glob("*.whl")
    install_product(app, wheel, cache, locked)
    python = app / "python/bin/python3"

    # The unbranded snapshot has a placeholder credits page. Extract the Chromium notices from
    # Google's full Linux build of the same version. Only its notice text goes into the package.
    run("unzip", "-q", cache / "chromium-notices.zip", "-d", tmp / "credits")
    run(python, "-I", "-B", HERE / "credits.py", tmp / "credits/chrome-linux64/chrome", app / "notices/Chromium-credits.txt")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as output_stage:
        archive = Path(output_stage) / (NAME + ".tar.gz")
        run("tar", "--sort=name", "--mtime=@0", "--owner=0", "--group=0", "--numeric-owner",
            "-I", "gzip -1", "-cf", archive, "-C", tmp, NAME)
        archive_hash = digest(archive)
        checksum = archive.with_name(NAME + ".sha256")
        checksum.write_text(f"{archive_hash}  {archive.name}\n")
        archive.replace(out / archive.name)
        checksum.replace(out / checksum.name)
    print(out / archive.name, archive_hash, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/officecli-desktop-build")
    parser.add_argument("--output", type=Path, default=REPO / "dist/desktop")
    args = parser.parse_args()
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        parser.error("The Ubuntu AMD64 pilot needs a native Linux x86_64 build host.")
    with tempfile.TemporaryDirectory(prefix="officecli-build-") as tmp:
        assemble(args.cache.resolve(), args.output.resolve(), Path(tmp))


if __name__ == "__main__":
    main()
