# vibe-check-vi

**A Claude skill for vibe coding that commits in small steps, reports whether a change compiles, runs, or was verified, and won't hide errors behind silent stubs or empty catch blocks. Includes a standalone repo audit script.**

AI can write code faster than anyone can read it. That's great until the project turns into a pile of 4,000-line diffs, `renderer_fixed_v2.cpp`, functions stubbed to `return 0`, errors hidden behind `catch (...) {}`, and an AI that says "Done! ✅" about code nobody ran.

This skill changes how Claude works when you're building mostly by prompting:

- **Checks you can undo first.** It sets up git if it's missing and commits between steps.
- **Proves before it claims.** Every change is reported as *compiles*, *runs*, or *verified*, never just "fixed".
- **No silent stubs.** Unimplemented code logs itself and gets tracked, so the crash doesn't turn up three systems away.
- **Fixes errors at the root**, first error first, instead of suppressing them.
- **Edits instead of rewriting.** No `_v2` / `_new` / `_fixed` copies of the same file.
- **Doesn't invent APIs.** If it isn't sure a function behaves a certain way, it says so and checks.
- **Keeps the repo clean.** No secrets, build output, or copyrighted game files.
- **Ends with an honest status:** what changed, how it was verified, what's still unknown, and the next step.

It was built with the wave of AI-assisted **game ports, static recompilers, and emulators** in mind, so it includes a dedicated guide for that kind of project (reference traces, stub registries, crash triage, version pinning, milestones), with notes for Xbox Series (GDK) targets. The core rules work for any codebase.

## What's inside

```
vibe-check-vi/
├── SKILL.md                         # the rules Claude follows
├── references/
│   ├── porting-and-recomp.md        # loaded for port / recomp / emulator / decomp work
│   └── pr-checklist.md              # loaded before opening a PR to someone else's project
└── scripts/
    └── vibe_check.py                # repo hygiene audit (Python 3, no dependencies)
```

## Install

**Claude Code:** copy the `vibe-check-vi` folder into your skills directory:

```bash
# personal (all projects)
cp -r vibe-check-vi ~/.claude/skills/
# or per project
cp -r vibe-check-vi .claude/skills/
```

On Windows (PowerShell):

```powershell
Copy-Item -Recurse vibe-check-vi "$env:USERPROFILE\.claude\skills\"
```

**Claude apps (claude.ai / desktop):** zip the `vibe-check-vi` folder and upload it in the Skills section of your settings.

The skill turns on by itself when you're vibe coding, for example when you say "just make it work", paste a wall of compiler errors, ask to stub something, or are working on a port or emulator. You can also ask for it directly: *"run a vibe check on this repo"*.

## The audit script on its own

You don't need Claude to use the audit:

```bash
python vibe-check-vi/scripts/vibe_check.py path/to/your/repo
```

It reports (and never changes anything):

| Severity | Checks |
|---|---|
| HIGH | no git repo or no commits yet, committed secrets/API keys, committed game binaries or platform files |
| MEDIUM | no `.gitignore`, secrets in untracked files `.gitignore` doesn't cover, lots of uncommitted changes, huge files, `_v2`/`_fixed`/`_backup` duplicates, silent stubs (`// TODO` + `return 0`) |
| LOW | swallowed errors (`catch (...) {}`, `except: pass`, `@ts-ignore`, disabled warnings; MEDIUM if more than 3 of one kind), no project notes file |
| INFO | TODO/FIXME/STUB counts |

## Scope

This skill covers code quality and process. It does **not** help with jailbreaking consoles, dumping or decrypting games, getting around DRM, getting copyrighted files, or working with leaked builds, and it tells contributors to keep game files out of repos. That's the legal line, and it's also what keeps an open-source project from getting taken down.

## Contributing

PRs are welcome, and yes, the PR checklist in `references/pr-checklist.md` applies here too. Good contributions:

- New failure patterns you've seen in AI-written code (with a real example)
- Detection rules for `vibe_check.py` that don't cause many false positives
- Guides for other kinds of project (web apps, mobile, ML pipelines)

## License

MIT. See [LICENSE](LICENSE).
