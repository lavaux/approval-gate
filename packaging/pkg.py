#!/usr/bin/env python3
"""Packaging helper called by the Makefiles of approval-gate and mcp-notmuch. Stdlib only.

Layout, under ROOT + PREFIX:
    lib/<name>/            relocatable virtual environment holding the package
    bin/<entry>            relative symlinks to lib/<name>/bin/<entry>
    share/doc/<name>/      README and other docs
    <unitdir>/<unit>       systemd user unit, if any (lib/systemd/user, or
                           share/systemd/user for a prefix inside $HOME)

Commands:
    stage    build that tree (ROOT may be empty for a real install)
    control  write DEBIAN/control for a staged tree
    unstage  remove an installed tree (only the paths stage creates)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def run(*argv: str, **kw) -> subprocess.CompletedProcess:
    print("+", " ".join(argv), file=sys.stderr)
    return subprocess.run(argv, check=True, **kw)


def unit_dir(prefix: str) -> str:
    home = os.path.expanduser("~")
    if prefix == home or prefix.startswith(home + "/"):
        return "share/systemd/user"
    return "lib/systemd/user"


def python_minor(python: str) -> tuple[int, int]:
    out = subprocess.run([python, "-c", "import sys; print(*sys.version_info[:2])"],
                         check=True, capture_output=True, text=True).stdout.split()
    return int(out[0]), int(out[1])


def safe_libdir(root: str, prefix: str, name: str) -> Path:
    if not name or "/" in name or name in (".", ".."):
        sys.exit(f"bad package name {name!r}")
    p = Path(root + prefix) / "lib" / name
    if p.name != name or p.parent.name != "lib":
        sys.exit(f"refusing unexpected library path {p}")
    return p


def stage(a) -> None:
    prefix = a.prefix.rstrip("/")
    if not prefix.startswith("/"):
        sys.exit("prefix must be an absolute path")
    base = Path(a.root + prefix)
    lib = safe_libdir(a.root, prefix, a.name)
    if lib.exists():
        shutil.rmtree(lib)
    lib.parent.mkdir(parents=True, exist_ok=True)
    run("uv", "venv", "--quiet", "--relocatable", "--python", a.python, str(lib))
    py = str(lib / "bin" / "python")
    if a.requirements:
        run("uv", "pip", "install", "--quiet", "--python", py, "--no-deps", "-r", a.requirements)
    run("uv", "pip", "install", "--quiet", "--python", py, "--no-deps", *a.wheel)
    # Fail now, not at first use, if the lock missed a dependency.
    run("uv", "pip", "check", "--python", py)

    bindir = base / "bin"
    bindir.mkdir(parents=True, exist_ok=True)
    for entry in a.entry:
        target = lib / "bin" / entry
        if not target.exists():
            sys.exit(f"entry point {entry} missing from {lib}/bin")
        link = bindir / entry
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to(Path("..") / "lib" / a.name / "bin" / entry)

    if a.unit:
        udir = base / unit_dir(prefix)
        udir.mkdir(parents=True, exist_ok=True)
        text = Path(a.unit).read_text()
        text = text.replace("@BINDIR@", f"{prefix}/bin").replace(
            "@DOCDIR@", f"{prefix}/share/doc/{a.name}")
        (udir / Path(a.unit).name).write_text(text)

    if a.doc:
        ddir = base / "share" / "doc" / a.name
        ddir.mkdir(parents=True, exist_ok=True)
        for d in a.doc:
            shutil.copy2(d, ddir / Path(d).name)


def control(a) -> None:
    major, minor = python_minor(a.python)
    depends = [f"python3 (>= {major}.{minor})", f"python3 (<< {major}.{minor + 1})", *a.depends]
    size_kb = sum(f.stat().st_size for f in Path(a.root).rglob("*")
                  if f.is_file() and not f.is_symlink()) // 1024
    deb = Path(a.root) / "DEBIAN"
    deb.mkdir(parents=True, exist_ok=True)
    lines = [
        f"Package: {a.name}",
        f"Version: {a.version}",
        f"Architecture: {a.arch}",
        f"Maintainer: {a.maintainer}",
        f"Installed-Size: {size_kb}",
        f"Depends: {', '.join(depends)}",
    ]
    if a.recommends:
        lines.append(f"Recommends: {', '.join(a.recommends)}")
    lines += ["Section: mail" if a.section == "mail" else f"Section: {a.section}",
              "Priority: optional", f"Description: {a.description}"]
    (deb / "control").write_text("\n".join(lines) + "\n")


def unstage(a) -> None:
    prefix = a.prefix.rstrip("/")
    lib = safe_libdir("", prefix, a.name)
    for entry in a.entry:
        link = Path(prefix) / "bin" / entry
        if link.is_symlink() and os.readlink(link).endswith(f"lib/{a.name}/bin/{entry}"):
            link.unlink()
            print(f"removed {link}")
    if a.unit:
        u = Path(prefix) / unit_dir(prefix) / Path(a.unit).name
        if u.exists():
            u.unlink()
            print(f"removed {u}")
    doc = Path(prefix) / "share" / "doc" / a.name
    if doc.is_dir():
        shutil.rmtree(doc)
    if lib.is_dir():
        shutil.rmtree(lib)
        print(f"removed {lib}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stage")
    s.add_argument("--root", default="")
    s.add_argument("--prefix", required=True)
    s.add_argument("--name", required=True)
    s.add_argument("--python", default="/usr/bin/python3")
    s.add_argument("--requirements")
    s.add_argument("--wheel", action="append", required=True)
    s.add_argument("--entry", action="append", default=[])
    s.add_argument("--unit")
    s.add_argument("--doc", action="append", default=[])
    s.set_defaults(func=stage)
    c = sub.add_parser("control")
    c.add_argument("--root", required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--version", required=True)
    c.add_argument("--arch", required=True)
    c.add_argument("--python", default="/usr/bin/python3")
    c.add_argument("--depends", action="append", default=[])
    c.add_argument("--recommends", action="append", default=[])
    c.add_argument("--maintainer", required=True)
    c.add_argument("--section", default="utils")
    c.add_argument("--description", required=True)
    c.set_defaults(func=control)
    u = sub.add_parser("unstage")
    u.add_argument("--prefix", required=True)
    u.add_argument("--name", required=True)
    u.add_argument("--entry", action="append", default=[])
    u.add_argument("--unit")
    u.set_defaults(func=unstage)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
