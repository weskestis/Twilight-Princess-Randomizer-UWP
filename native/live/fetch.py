"""Stage the pinned standalone generator and SDK headers for a C++23 UWP build."""
import argparse
import hashlib
import io
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
PIN = "1f24e81303536db4b77f49d057a8ec1f11162000"
# Standalone generator, game-independent SDK headers and upstream dependencies.
REPOS = {
    "TwilitRealm/dusklight-randomizer": (PIN, ["generator", "CMakeLists.txt"]),
    "TwilitRealm/dusklight": ("cc279a3f3098c91caedced0031e3462bdfa2373b",
                             ["sdk/include/mods", "include/helpers/bits.hpp"]),
    "TwilitRealm/embed": ("408567ae3eb296f3aa8d00e1c57d0b7d28ce992b", ["script"]),
    "jbeder/yaml-cpp": ("56e3bb550c91fd7005566f19c079cb7a503223cf", ["include", "src"]),
    "matheusgomes28/base64pp": ("736345896182b50babfe6eaa10b211b90d6abb0b", ["base64pp"]),
    "fmtlib/fmt": ("407c905e45ad75fc29bf0f9bb7c5c2fd3475976f", ["include/fmt", "src/format.cc"]),
}


def checked_out(repo, revision):
    return (repo.is_dir() and subprocess.run(
        ["git", "-C", repo, "cat-file", "-e", revision + "^{commit}"],
        stderr=subprocess.DEVNULL).returncode == 0)


def extract(repo_root, root, offline):
    # Read committed objects, including in a checkout with local modifications.
    for name, (pin, paths) in REPOS.items():
        key = name.split("/")[1]
        repo = repo_root / key
        if not checked_out(repo, pin):
            if offline or repo.exists():
                raise RuntimeError(f"{repo} needs the Git commit {pin}")
            subprocess.run(["git", "init", "--quiet", "--bare", repo], check=True)
            try:
                subprocess.run(["git", "-C", repo, "fetch", "--depth=1", "--no-tags",
                                "https://github.com/" + name + ".git", pin], check=True)
            except subprocess.CalledProcessError:
                raise RuntimeError(f"Could not fetch {name}. Fetch {pin} into {repo} and retry.") from None
        archive = subprocess.check_output(["git", "-C", repo, "archive", pin, "--", *paths])
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for entry in tar:
                if not entry.isfile():
                    continue
                target = root / key / entry.name
                if not target.resolve().is_relative_to(root / key):
                    raise RuntimeError(f"Invalid archive entry {entry.name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(tar.extractfile(entry).read())


def embeds(root, sources):
    # Use the pinned TwilitRealm/embed C++ templates in production mode.
    # Its CMake step expands a hex byte array and indexes embedded resource names.
    scripts = root / "embed/script"
    header = (scripts / "embed_header_file_template.hpp").read_text()
    template = (scripts / "embed_source_file_template.cpp").read_text()
    project = root / "dusklight-randomizer"
    paths = {name for src in sources for name in
             re.findall(r'RANDO_DATA_PATH\s*"([^"]+)"', src.read_text(encoding="utf-8"))}
    declarations, returns = [], []
    with (root / "resources.cpp").open("w", encoding="utf-8") as out:
        for name in sorted(paths):
            path = "generator/data/" + name
            identifier = re.sub("[^a-z0-9_]", "_", "randomizer_embeds_" + path.lower())
            data = (project / path).read_bytes()
            declarations.append(f"static EmbeddedFile {identifier};")
            returns.append(f'if constexpr (identifier == "{path}") '
                           f'{{ return EmbedInternal::{identifier}; }} else ')
            # Avoid MSVC's concatenated literal size limit. Battery's str()
            # expects a terminating zero even though the view excludes it.
            out.write("static const unsigned char " + identifier + "_bytes[] = {\n")
            for i in range(0, len(data), 80):
                out.write(",".join(map(str, data[i:i+80])) + ",\n")
            out.write("0};\n")
            literal = "reinterpret_cast<const char*>(" + identifier + "_bytes)"
            section = template
            for key, value in dict(FILENAME=path, IDENTIFIER=identifier, FILESIZE=str(len(data)),
                                   GENERATED_BYTE_ARRAY=literal, FULL_PATH=path).items():
                section = section.replace("$" + "{" + key + "}", value)
            out.write(section + "\n")
    (root / "battery").mkdir(exist_ok=True)
    header = header.replace("$" + "{EMBEDDED_FILES_DECLARATIONS}", "\n".join(declarations))
    header = header.replace("$" + "{EMBEDDED_FILES_RETURNS}", "\n".join(returns))
    (root / "battery/embed.hpp").write_text(header)


def profile(root):
    text = "#pragma once\n#include <string_view>\nnamespace cr_profile {\n"
    for name in ("settings", "plando"):
        value = (HERE / (name + ".yaml")).read_text(encoding="utf-8")
        if ')CRLIVE"' in value:
            raise ValueError("Profile delimiter collision")
        text += f'inline constexpr std::string_view {name} = R"CRLIVE({value})CRLIVE";\n'
    (root / "cr_profile.hpp").write_bytes((text + "}\n").encode("utf-8"))


def prepare(root):
    project = root / "dusklight-randomizer"
    manifest = (project / "CMakeLists.txt").read_text(encoding="utf-8")
    if 'set(RANDOMIZER_VERSION "1.0.6")' not in manifest:
        raise ValueError("Unexpected generator version")
    block = manifest.split("set(RANDOMIZER_GENERATOR_SOURCES", 1)[1].split(")", 1)[0]
    sources = [project / path for path in block.split()]
    if len(sources) != 32 or not all(p.is_file() for p in sources):
        raise ValueError("Unexpected generator source list")
    embeds(root, sources)
    profile(root)
    export = root / "base64pp/base64pp/include/base64pp/base64pp_export.h"
    export.write_bytes(b"#define BASE64PP_EXPORT\n")
    pinned = "\n".join(name + " " + rev for name, (rev, _) in REPOS.items()) + "\n"
    (root / "revisions.txt").write_bytes(pinned.encode("ascii"))
    files = [str(p.relative_to(root).as_posix()) for p in sources]
    (root / "units.txt").write_bytes(("\n".join(files) + "\n").encode("ascii"))
    hashes = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name != "sha256.txt":
            hashes.append(hashlib.sha256(p.read_bytes()).hexdigest() + "  " +
                          p.relative_to(root).as_posix())
    (root / "sha256.txt").write_bytes(("\n".join(hashes) + "\n").encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("D:/cx"))
    parser.add_argument("--checkouts", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    parent = args.root.resolve()
    parent.mkdir(parents=True, exist_ok=True)
    root = parent / "crgen"
    if root.exists():
        parser.error(f"{root} already exists. Supply a fresh build directory.")
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        work = Path(tmp) / "crgen"
        extract(args.checkouts or parent / "crgen-git", work, args.offline)
        prepare(work)
        work.rename(root)
    print((root / "revisions.txt").read_text())


if __name__ == "__main__":
    main()
