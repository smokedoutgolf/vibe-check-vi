# Pull request checklist (for AI-assisted contributions)

Maintainers can tell when a PR was generated and never read. Those PRs eat review time and usually get closed. Go through this with the user before opening one.

## Before opening

- [ ] **One purpose.** The PR does one thing. Unrelated fixes go in separate PRs.
- [ ] **Small.** If it's over a few hundred lines, look for a way to split it.
- [ ] **No noise.** No reformatting of untouched code, no renamed variables outside the change, no stray debug prints, no `_v2` files, no generated build output.
- [ ] **Builds from a clean checkout** using the project's documented build steps, on at least one supported platform.
- [ ] **Tested.** Ran the project's tests if it has them. For behavior changes, say exactly what was tried and what happened (e.g. "Game X now gets past the title screen; before, it crashed in Y").
- [ ] **Follows the project's rules.** Read CONTRIBUTING.md, the code style, and any policy on AI-generated contributions. Some projects require disclosure, and some don't accept AI-written code at all.
- [ ] **No copyrighted or secret material**: no game files, keys, firmware, credentials, or big pasted disassembly.
- [ ] **Licenses compatible** for any borrowed code.

## The understanding test

The contributor should be able to answer, without asking the AI:
- What problem does this fix, and how did you confirm it?
- Why is the change in *this* place, rather than somewhere else?
- What could this break?

If they can't, the PR isn't ready. Help them walk through the diff until they can. That's the most useful thing you can do here.

## PR description template

```
## What
One or two sentences on what changed.

## Why
The problem, with a link to the issue if there is one.

## How I tested
Exact steps and results. Platform/OS.

## Notes
Known limitations, follow-ups, anything reviewers should look at closely.
AI assistance: <per project policy>
```

## During review

Reply to review comments yourself, in your own words. If a reviewer asks for a change, make that change and only that change, then push. Don't regenerate the whole PR.
