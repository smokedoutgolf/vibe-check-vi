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

SECRET_PATTERNS = [
    ("private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("OpenAI/Anthropic-style key", re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{20,}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("hardcoded secret assignment", re.compile(
        r"(?i)\b(api[_-]?key|secret|token|password|passwd)\b\s*[:=]\s*['\"][^'\"\s]{12,}['\"]")),
]

DUPLICATE_NAME = re.compile(
    r"(?i)(?:[_\-. ](?:v\d+|new|old|fixed|fix|backup|bak|copy|final|orig|working|test\d*|tmp|temp)"
    r"|\(\d+\)| - copy)$"
)

SWALLOW_PATTERNS = [
    ("empty catch (C++/C#/Java/JS)", re.compile(r"catch\s*\([^)]*\)\s*\{\s*\}")),
    ("except: pass (Python)", re.compile(r"except(?:\s+[\w.]+(?:\s+as\s+\w+)?)?\s*:\s*\n?\s*pass\b")),
    ("@ts-ignore / @ts-nocheck", re.compile(r"@ts-(?:ignore|nocheck)")),
    ("disabled compiler warnings", re.compile(r"#pragma\s+warning\s*\(\s*disable|#pragma\s+(?:GCC|clang)\s+diagnostic\s+ignored")),
    ("eslint-disable", re.compile(r"eslint-disable(?!-next-line)")),
]

MARKER = re.compile(r"\b(TODO|FIXME|HACK|XXX|STUB|UNIMPLEMENTED|NOT_IMPLEMENTED)\b")

# A stub that claims success: a TODO/STUB marker within a couple of lines of a bare "return 0/true/success".
QUIET_RETURN = re.compile(r"^\s*return\s+(?:0|true|True|S_OK|OK|SUCCESS|\w*_OK|nullptr|NULL|None)?\s*;?\s*$")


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
        if b"\x00" in data[:8000]:
            return None
        return data.decode("utf-8", errors="replace")
    except OSError:
        return None


def main():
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
    tracked = None
    if code is None:
        findings.append(("INFO", "git not found on PATH; skipped git checks", []))
    elif code != 0 or out.strip() != "true":
        findings.append(("HIGH", "Not a git repository: there is no way to undo a bad AI edit",
                         ["Run: git init && git add -A && git commit -m \"Initial snapshot\""]))
    else:
        _, ls = git(repo, "ls-files", "-z")
        tracked = {os.path.normpath(p) for p in ls.split("\0") if p}
        _, st = git(repo, "status", "--porcelain")
        dirty = [l for l in st.splitlines() if l.strip()]
        if len(dirty) > 30:
            findings.append(("MEDIUM", f"{len(dirty)} uncommitted changes: commit working steps more often",
                             ["Small commits make `git checkout` / `git bisect` useful."]))
        _, cnt = git(repo, "rev-list", "--count", "HEAD")
        if cnt.strip().isdigit() and int(cnt.strip()) < 3:
            findings.append(("LOW", f"Only {cnt.strip()} commit(s) in history", []))

    if not os.path.exists(os.path.join(repo, ".gitignore")):
        findings.append(("MEDIUM", "No .gitignore: build output, secrets and game files can get committed", []))

    notes = [n for n in ("NOTES.md", "CLAUDE.md", "AGENTS.md", "README.md") if os.path.exists(os.path.join(repo, n))]
    if not any(n in notes for n in ("NOTES.md", "CLAUDE.md", "AGENTS.md")):
        findings.append(("LOW", "No project notes file (NOTES.md / CLAUDE.md): AI sessions will keep forgetting decisions", []))

    # --- walk files ---
    large, binaries, secrets_files, secret_hits = [], [], [], []
    dup_names, swallow = [], defaultdict(list)
    markers = Counter()
    quiet_stubs = []
    stems = defaultdict(list)
    code_files = 0

    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for name in files:
            full = os.path.join(root, name)
            if os.path.abspath(full) == os.path.abspath(__file__):
                continue  # don't flag this script's own pattern strings
            rel = os.path.normpath(os.path.relpath(full, repo))
            is_tracked = tracked is None or rel in tracked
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
            if name.lower() in SECRET_FILES and is_tracked:
                secrets_files.append(rel + tag)

            if ext in CODE_EXT:
                code_files += 1
                base = DUPLICATE_NAME.sub("", stem)
                stems[(os.path.dirname(rel), base.lower(), ext)].append(rel)
                if DUPLICATE_NAME.search(stem):
                    dup_names.append(rel)

            if ext in CODE_EXT or ext in {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env", ""}:
                text = read_text(full)
                if text is None:
                    continue
                for label, pat in SECRET_PATTERNS:
                    m = pat.search(text)
                    if m:
                        line = text.count("\n", 0, m.start()) + 1
                        secret_hits.append(f"{rel}:{line}  ({label})")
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
    if binaries:
        findings.append(("HIGH", "Binaries / game or platform files committed (legal + repo-size risk)",
                         binaries))
    if large:
        findings.append(("MEDIUM", f"Files over {a.large_mb:g} MB", large))
    real_dups = [v for v in stems.values() if len(v) > 1]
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
