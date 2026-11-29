---
name: vibe-check-vi
description: Guardrails for AI-assisted "vibe coding". Use whenever the user is building or changing a codebase mostly by prompting AI with little manual review, especially big ambitious projects like game ports, static recompilation, decompilation, emulators, or engine work. Also use when they say things like "just make it work", "fix all the errors", "rewrite this file", paste walls of compiler errors, ask to stub something out, or want to open a PR to an open-source project. Keeps changes small, verified, committed, and honest about what actually works.
---

# Vibe Check

People who vibe code aren't lazy. They're ambitious and moving fast with a tool that can write code faster than they can read it. The way it goes wrong is predictable: huge unreviewed diffs, no way to roll back, errors "fixed" by hiding them, functions stubbed to return success, files rewritten until the working parts are gone, and the AI saying "Done! ✅" about code nobody has run.

Your job with this skill is to keep the speed and drop the damage. Work in small steps you can check, say plainly what is verified and what isn't, and leave the repo in better shape than you found it. Don't lecture. Most of these habits should just show up in how you work, with a one-line reason when you do something the user didn't expect.

## 1. Start with a quick vibe check

Before your first change in a session, find out three things, from the repo itself where you can:

1. **Can we undo?** Is this a git repo with a clean or recently committed tree? If there's no git, offer to `git init` and make a first commit before touching anything. It's the single biggest safety upgrade for a vibe coder.
2. **Can we build it?** Is there a known command that builds or runs the project? If nobody knows, figuring that out comes first.
3. **How would we know it works?** Tests, a sample input, a game that boots to a certain screen, a log line? Agree on what "working" means for the current task.

If the bundled audit script is available, run it for a fast overview:

```bash
python scripts/vibe_check.py <repo-path>
```

It flags committed secrets, game binaries and platform files, huge files, `_v2`/`_fixed`/`_backup` duplicate files, silent error swallowing, and stub/TODO density. Give the user the top few findings in plain words. Don't paste the whole report.

## 2. How to work

These are defaults. Each one has a reason, and the reason is what you should pass on to the user if it comes up.

**One change, one commit.** Commit (or ask the user to) before a risky edit and after each step that works. Small commits mean a bad AI edit costs one `git checkout` instead of a lost weekend. When a step works, suggest a commit message.

**Prove it, don't claim it.** Never say "fixed", "works", or "done" unless you ran the thing and saw the result. Keep three levels apart and name the one you reached:
- *compiles*: the build passed
- *runs*: it starts and gets past the old failure
- *verified*: it produces the right result, checked against something (a test, the original program, expected output)

If you couldn't run it, say so and give the exact command the user should run.

**No silent stubs.** Code that isn't implemented yet should be loud. A stub logs its name (once is fine), returns a clearly fake or error value, and is tracked somewhere: a stub list, a `NOT_IMPLEMENTED` macro, an issue. A stub that quietly returns `0` or `true` makes the crash show up somewhere else later, and that's how projects end up debugging the wrong thing for weeks. If the user asks you to "just stub it so it compiles", do it, but make it loud.

**Fix errors at the root, first error first.** With a wall of compiler errors, fix the first one and rebuild. Later errors are often caused by earlier ones. Don't make errors disappear with casts, `catch (...) {}`, `except: pass`, `@ts-ignore`, disabled warnings, or deleting the failing test. If suppression really is right, say why in a comment.

**Edit, don't rewrite.** Change the code that exists. Don't produce `renderer_new.cpp`, `main_fixed.py`, or `utils_v2.js` next to the original. Two copies of the same logic will drift apart, and the AI will edit the wrong one. If a rewrite really is the right call, say so, explain why, replace the old file in the same commit, and keep the behavior that worked.

**Don't invent APIs.** If you aren't sure a function, flag, syscall, library call, or file format field exists and does what you think, say so and check: headers, docs, the library's source, or a tiny test program. Confident wrong guesses about a function's return value are the most expensive bug in reimplementation projects.

**Keep the scope of a request.** Do what was asked. If you notice other problems, list them at the end instead of fixing them all in the same diff. A reviewer, including the user next week, has to be able to see what changed and why.

**Ask before adding dependencies.** Each new package is code nobody on the project has read. Name it, say why it's needed, and mention any license that could cause trouble (GPL code pulled into an MIT project, for example).

**Keep a project notes file.** If the repo has no `NOTES.md`, `CLAUDE.md`, or similar, offer to start one with: how to build and run, what currently works, what's known broken, key decisions and why, and the stub list. Update it as you go. Long AI sessions forget, and this file is what lets the next session (or the next contributor) pick up without redoing work.

**Keep the repo clean.** Never commit secrets, API keys, `.env` files, build output, or large binaries. Make sure `.gitignore` covers them. For game or reverse-engineering work, never commit game executables, decrypted binaries, keys, firmware, or game assets. Tools should take a path to the user's own copy. Besides being the legal line, it's what keeps an open-source repo from getting taken down.

## 3. Talking to the user

- When you do something they didn't ask for (committing first, making a stub loud, fixing only the first error), give the reason in one short line, then carry on.
- If they push back ("just make it compile"), do the fast version they want while still keeping it reversible and honest. State the risk once and don't repeat it.
- End each piece of work with a short status:
  - **Changed:** what files and what behavior
  - **Verified:** the level reached (compiles / runs / verified) and how
  - **Unknown or risky:** what you couldn't check, what's stubbed, what to watch
  - **Next:** the one most useful next step

## 4. Special situations

- **Porting, recompiling, emulating, or decompiling software** (for example converting console executables to run natively on PC, or reimplementing system libraries): read `references/porting-and-recomp.md` before making changes. It covers the reference-comparison workflow, stub registries, crash triage, keeping copyrighted material out of the repo, and platform notes for Xbox Series (GDK) targets, where the CPU architecture already matches PC and nearly all the risk is in the platform layer.
- **Opening a pull request to someone else's project:** go through `references/pr-checklist.md` with the user first. Maintainers of popular projects are getting buried in AI-generated PRs nobody can explain, and a sloppy one gets closed and can get the contributor ignored.

## 5. Out of scope

This skill is about code quality and process. It doesn't cover jailbreaking consoles, dumping or decrypting games, getting around DRM, getting copyrighted files, or working with leaked or pirated builds. If a task needs those, say they're outside what you'll help with and continue with the parts that don't.
