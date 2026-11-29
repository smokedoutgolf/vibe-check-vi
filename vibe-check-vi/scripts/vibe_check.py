#!/usr/bin/env python3
"""vibe_check.py - quick hygiene audit for AI-assisted ("vibe coded") repos.

Usage:
    python vibe_check.py [repo_path] [--max-items N] [--large-mb MB]

Standard library only. Works on Windows, macOS, and Linux.
Reports problems; never changes anything.
"""

import argparse
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict

SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "env", "__pycache__", ".idea", ".vscode",
    "build", "dist", "out", "target", "bin", "obj", ".next", ".cache", "vendor",
    "third_party", "external", "deps", "cmake-build-debug", "cmake-build-release",
}

CODE_EXT = {
    ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh", ".inl", ".rs", ".go", ".py",
    ".js", ".jsx", ".ts", ".tsx", ".cs", ".java", ".kt", ".swift", ".m", ".mm",
    ".lua", ".gd", ".glsl", ".hlsl", ".wgsl", ".zig", ".rb", ".php", ".sh", ".ps1",
}

# Files that are usually game data, platform binaries, or build output.
BINARY_EXT = {
    ".elf", ".self", ".sprx", ".prx", ".pkg", ".iso", ".bin", ".rpf", ".pak", ".nsp",
    ".xci", ".xex", ".nso", ".wad", ".cso", ".chd", ".xvc", ".xvd", ".msixvc", ".msix",
    ".appx", ".dll", ".so", ".dylib", ".exe",
    ".lib", ".a", ".o", ".obj", ".pdb", ".ilk",
}

SECRET_FILES = {".env", ".env.local", ".env.production", "id_rsa", "id_ed25519",
                "credentials.json", "service-account.json"}
# Binary keystores can't be content-scanned, so they're flagged by extension.
SECRET_EXT = {".p12", ".pfx", ".keystore", ".jks"}

# Non-code files that are read and scanned for secrets.
TEXT_EXT = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".env", ".properties",
            ".xml", ".tf", ".tfvars", ".pem", ".key", ".md", ".txt", ""}

SECRET_PATTERNS = [
    ("private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("OpenAI/Anthropic-style key", re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{20,}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    # Keyword anywhere in the name (DB_PASSWORD, clientSecret, SECRET_KEY); optional quote for JSON keys.
    ("hardcoded secret assignment", re.compile(
        r"(?i)\b\w*(?:api[_-]?key|secret|token|password|passwd)\w*['\"]?\s*[:=]\s*['\"][^'\"\s]{12,}['\"]")),
]

# Unquoted KEY=value lines (.env, .ini, .properties, YAML). Not used on source code, where
# `token = some_long_variable_name` is normal. Values like ${VAR} are references, not secrets.
CONFIG_SECRET = ("hardcoded secret assignment", re.compile(
    r"(?im)^[ \t]*(?:export[ \t]+)?[\w.-]*(?:api[_-]?key|secret|token|password|passwd)[\w.-]*"
    r"[ \t]*[:=][ \t]*(?![$%{<])[^'\"\s#]{12,}[ \t\r]*$"))

DUPLICATE_NAME = re.compile(
    r"(?i)(?:[_\-. ](?:new|old|fixed|fix|backup|bak|copy|final|orig|working|tmp|temp)"
    r"|\(\d+\)| - copy)(?:[_\-. ]v\d+)*$"
)
# All trailing copy/version suffixes, stripped to group a file with its original. A bare "_v2"
# only counts when the unsuffixed file sits next to it (api_v1.py + api_v2.py alone are fine).
COPY_SUFFIXES = re.compile(
    r"(?i)(?:[_\-. ](?:v\d+|new|old|fixed|fix|backup|bak|copy|final|orig|working|tmp|temp)"
    r"|\(\d+\)| - copy)+$"
)

SWALLOW_PATTERNS = [
    ("empty catch (C++/C#/Java/JS)", re.compile(
        r"catch\s*(?:\([^)]*\)\s*)?\{\s*(?:/\*.*?\*/\s*|//[^\n]*\s*)*\}")),
    ("except: pass (Python)", re.compile(
        r"except(?:\s*\([^)]*\)|\s+[\w.]+)?(?:\s+as\s+\w+)?\s*:\s*\n?\s*pass\b")),
    ("@ts-ignore / @ts-nocheck", re.compile(r"@ts-(?:ignore|nocheck)")),
    ("disabled compiler warnings", re.compile(r"#pragma\s+warning\s*\(\s*disable|#pragma\s+(?:GCC|clang)\s+diagnostic\s+ignored")),
    ("eslint-disable", re.compile(r"eslint-disable(?!-next-line)")),
]

MARKER = re.compile(r"\b(TODO|FIXME|HACK|XXX|STUB|UNIMPLEMENTED|NOT_IMPLEMENTED)\b")

# A stub that claims success: a TODO/STUB marker within a couple of lines of a bare "return 0/true/success".
# Also bare `return` / `return;`, and a trailing comment (`return 0; // TODO`).
QUIET_RETURN = re.compile(
    r"^\s*return\b\s*(?:0|true|True|S_OK|OK|SUCCESS|\w*_OK|\w*_SUCCESS|nullptr|NULL|None)?\s*;?\s*"
    r"(?://.*|/\*.*|#.*)?$")


def git(repo, *args):
    try:
        r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
        return r.returncode, r.stdout
    except (OSError, subprocess.SubprocessError):
        return None, ""


def read_text(path, limit=2_000_000):
    try:
        if os.path.getsize(path) > limit:
            return None
        with open(path, "rb") as f:
            data = f.read()
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            return data.decode("utf-16", errors="replace")  # e.g. Windows PowerShell 5.1 `>` output
        if b"\x00" in data[:8000]:
            return None
        return data.decode("utf-8", errors="replace")
    except OSError:
        return None


def walk(repo, tracked, visible):
    """Yield (folder, file names) to audit, like os.walk.

    Outside git: everything except junk folders (SKIP_DIRS and dot-folders).
    In git: only files `git add -A` would see, so ignored files are skipped. Tracked files are
    always kept, even under build/ or .github/, because they're already committed.
    """
    if visible is None:
        for root, dirs, files in os.walk(repo):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            yield root, files
        return
    by_dir = defaultdict(list)
    for rel in sorted(visible):
        parts = rel.split(os.sep)
        if rel not in tracked and any(p in SKIP_DIRS or p.startswith(".") for p in parts[:-1]):
            continue
        if os.path.isfile(os.path.join(repo, rel)):
            by_dir[os.path.join(repo, *parts[:-1])].append(parts[-1])
    yield from by_dir.items()


def is_this_script(path):
    """This file or another copy of it, whose pattern strings would otherwise flag themselves."""
    if os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.realpath(__file__)):
        return True
    return (os.path.basename(path).lower() == "vibe_check.py"
            and "SECRET_PATTERNS = [" in (read_text(path) or ""))


def main():
    # Piped output on Windows defaults to the ANSI code page, which can't print every file name.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Hygiene audit for AI-assisted repos.")
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("--max-items", type=int, default=10, help="max examples listed per finding")
    ap.add_argument("--large-mb", type=float, default=10.0, help="size threshold for large files")
    a = ap.parse_args()

    repo = os.path.abspath(a.repo)
    if not os.path.isdir(repo):
        print(f"Not a directory: {repo}")
        return 2

    findings = []  # (severity, title, detail lines)
    sev_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}

    # --- git state ---
    code, out = git(repo, "rev-parse", "--is-inside-work-tree")
    tracked = visible = None
    nothing_tracked = False
    if code is None:
        findings.append(("INFO", "git not found on PATH; skipped git checks", []))
    elif code != 0 or out.strip() != "true":
        findings.append(("HIGH", "Not a git repository: there is no way to undo a bad AI edit",
                         ["Run: git init && git add -A && git commit -m \"Initial snapshot\""]))
    else:
        _, ls = git(repo, "ls-files", "-z")
        tracked = {os.path.normpath(p) for p in ls.split("\0") if p}
        nothing_tracked = not tracked  # fresh `git init`: check files as if there were no git yet
        # Tracked plus untracked-but-not-ignored: everything `git add -A` would pick up.
        _, ls = git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        visible = {os.path.normpath(p) for p in ls.split("\0") if p}
        _, st = git(repo, "status", "--porcelain")
        dirty = [l for l in st.splitlines() if l.strip()]
        if len(dirty) > 30:
            findings.append(("MEDIUM", f"{len(dirty)} uncommitted changes: commit working steps more often",
                             ["Small commits make `git checkout` / `git bisect` useful."]))
        head, _ = git(repo, "rev-parse", "--verify", "--quiet", "HEAD")
        if head != 0:
            findings.append(("HIGH", "Git repo has no commits yet: there is nothing to roll back to",
                             ["Fix the findings below, then: git add -A && git commit -m \"Initial snapshot\""]))
        else:
            _, cnt = git(repo, "rev-list", "--count", "HEAD")
            if cnt.strip().isdigit() and int(cnt.strip()) < 3:
                findings.append(("LOW", f"Only {cnt.strip()} commit(s) in history", []))

    if not os.path.exists(os.path.join(repo, ".gitignore")):
        findings.append(("MEDIUM", "No .gitignore: build output, secrets and game files can get committed", []))

    notes = [n for n in ("NOTES.md", "CLAUDE.md", "AGENTS.md", "README.md") if os.path.exists(os.path.join(repo, n))]
    if not any(n in notes for n in ("NOTES.md", "CLAUDE.md", "AGENTS.md")):
        findings.append(("LOW", "No project notes file (NOTES.md / CLAUDE.md): AI sessions will keep forgetting decisions", []))

    # --- walk files ---
    large, binaries, secrets_files, secret_hits, untracked_secrets = [], [], [], [], []
    dup_names, swallow = [], defaultdict(list)
    markers = Counter()
    quiet_stubs = []
    stems = defaultdict(list)
    code_files = 0

    for root, files in walk(repo, tracked, visible):
        for name in files:
            full = os.path.join(root, name)
            if is_this_script(full):
                continue  # don't flag this script's own pattern strings
            rel = os.path.normpath(os.path.relpath(full, repo))
            is_tracked = tracked is None or nothing_tracked or rel in tracked
            tag = "" if tracked is None else (" [tracked]" if rel in tracked else " [untracked]")
            stem, ext = os.path.splitext(name)
            ext = ext.lower()
            try:
                size = os.path.getsize(full)
            except OSError:
                continue

            if size > a.large_mb * 1024 * 1024:
                large.append(f"{rel} ({size / 1048576:.1f} MB){tag}")
            if ext in BINARY_EXT and is_tracked:
                binaries.append(rel + tag)
            if name.lower() in SECRET_FILES or ext in SECRET_EXT:
                (secrets_files if is_tracked else untracked_secrets).append(rel + tag)

            if ext in CODE_EXT:
                code_files += 1
                base = COPY_SUFFIXES.sub("", stem)
                stems[(os.path.dirname(rel), base.lower(), ext)].append(rel)
                if DUPLICATE_NAME.search(stem):
                    dup_names.append(rel)

            if ext in CODE_EXT or ext in TEXT_EXT:
                text = read_text(full)
                if text is None:
                    continue
                for label, pat in SECRET_PATTERNS + ([] if ext in CODE_EXT else [CONFIG_SECRET]):
                    m = pat.search(text)
                    if m:
                        line = text.count("\n", 0, m.start()) + 1
                        (secret_hits if is_tracked else untracked_secrets).append(f"{rel}:{line}  ({label}){tag}")
                if ext in CODE_EXT:
                    for label, pat in SWALLOW_PATTERNS:
                        for m in pat.finditer(text):
                            swallow[label].append(f"{rel}:{text.count(chr(10), 0, m.start()) + 1}")
                    lines = text.splitlines()
                    for i, ln in enumerate(lines):
                        mk = MARKER.search(ln)
                        if mk:
                            markers[mk.group(1)] += 1
                            window = lines[i:i + 4]
                            if any(QUIET_RETURN.match(w) for w in window):
                                quiet_stubs.append(f"{rel}:{i + 1}")

    if secret_hits or secrets_files:
        findings.append(("HIGH", "Possible secrets in the repo: rotate them and remove from history",
                         secrets_files + secret_hits))
    if untracked_secrets:
        findings.append(("MEDIUM", "Possible secrets in untracked files .gitignore doesn't cover: "
                                   "ignore them before `git add -A` commits them", untracked_secrets))
    if binaries:
        findings.append(("HIGH", "Binaries / game or platform files committed (legal + repo-size risk)",
                         binaries))
    if large:
        findings.append(("MEDIUM", f"Files over {a.large_mb:g} MB", large))
    def version_only(rel):
        stem = os.path.splitext(os.path.basename(rel))[0]
        return COPY_SUFFIXES.search(stem) and not DUPLICATE_NAME.search(stem)
    real_dups = [v for v in stems.values() if len(v) > 1 and not all(version_only(r) for r in v)]
    if dup_names or real_dups:
        detail = [" <-> ".join(v) for v in real_dups] + [d for d in dup_names if not any(d in v for v in real_dups)]
        findings.append(("MEDIUM", "Duplicate-looking files (_v2/_fixed/_backup/copy): logic will drift apart", detail))
    if quiet_stubs:
        findings.append(("MEDIUM", "Silent stubs: TODO/STUB marker next to a bare 'return success'",
                         quiet_stubs))
    for label, hits in swallow.items():
        hits = list(dict.fromkeys(hits))
        findings.append(("MEDIUM" if len(hits) > 3 else "LOW", f"Error swallowing / suppression: {label} ({len(hits)})", hits))
    total_markers = sum(markers.values())
    if total_markers:
        breakdown = ", ".join(f"{k}={v}" for k, v in markers.most_common())
        findings.append(("INFO", f"{total_markers} TODO/STUB-style markers across {code_files} code files ({breakdown})", []))

    # --- report ---
    findings.sort(key=lambda f: sev_rank[f[0]])
    print(f"# vibe check: {repo}\n")
    if not findings:
        print("No issues found. Nice.")
        return 0
    counts = Counter(f[0] for f in findings)
    print("Summary: " + ", ".join(f"{counts[s]} {s}" for s in ("HIGH", "MEDIUM", "LOW", "INFO") if counts[s]) + "\n")
    for sev, title, detail in findings:
        print(f"## [{sev}] {title}")
        for d in detail[:a.max_items]:
            print(f"  - {d}")
        if len(detail) > a.max_items:
            print(f"  - ... and {len(detail) - a.max_items} more")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
