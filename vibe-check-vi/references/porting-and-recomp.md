# Porting, recompilation, and emulation projects

Projects that take a program built for one platform and get it running on another, whether by static recompilation, decompilation, emulation, or reimplementing the platform's system libraries (HLE), fail in their own particular ways when vibe coded. The code *looks* plausible, so the AI's guesses about how the original platform behaves go unchecked until something crashes three systems away.

## Contents
1. The original is the oracle
2. Reimplementing system libraries
3. Stub registry
4. Crash triage
5. Determinism and regression
6. Graphics and shaders
7. Version pinning
8. Milestones
9. Legal and repo hygiene
10. Platform notes: Xbox Series (GDK) targets

## 1. The original is the oracle

The only ground truth is how the original software behaves on the original platform. Not the AI's memory, and not "it seems right".

- Build a **trace mode**: log each call into the platform layer (function name, arguments, return value, maybe a timestamp). Keep the format one line per call so traces can be diffed.
- Where a reference trace exists (from documentation, another open-source implementation, or the platform's own debug output where legitimately available), diff the port's trace against it. The first divergence is usually the bug. Later divergences are usually fallout from it.
- When the AI proposes how a function "should" behave, ask what the source is. Accept public documentation, SDK headers that can legally be read, the source of compatible-license implementations, and observed behavior. "I believe it returns 0" is not a source.

## 2. Reimplementing system libraries

For every reimplemented function, record in a comment or table:
- **Source of truth** for its behavior (link or note)
- **Confidence**: `verified`, `documented`, `guessed`
- **Known gaps**: edge cases, error paths, threading behavior not handled

Error codes and return-value conventions matter a lot. A function that returns success when the original returns "not ready" can change the program's whole control flow. Don't let the AI fill these in from vibes. Mark `guessed` honestly, so whoever debugs it later knows where to look first.

Watch for: calling conventions and struct layout/alignment differences between the platforms, endianness, pointer size, and synchronization primitives that behave differently (spurious wakeups, priority, timeouts).

## 3. Stub registry

Make unimplemented functions a tracked, visible list instead of scattered `return 0;` lines.

- One macro or helper, e.g. `STUB("sceFooBar")`, that logs the name once per run, increments a counter, and returns a clearly distinguishable value.
- On exit (or on a hotkey), print a summary: which stubs were hit and how often.
- Generate the list of functions the original program imports and show how many are implemented, stubbed, or missing. That's the project's honest progress bar, much better than "it compiles".
- Rank stub work by how often the stub is hit and how early in startup.

## 4. Crash triage

- Get a real backtrace with symbols. Build with debug info. On Windows, use a debugger or crash dumps. On Linux, gdb/lldb plus AddressSanitizer.
- Map the crashing address back to the **original program's function** where possible. The fix usually belongs in the platform layer that gave that function bad data, not at the crash site.
- Fix the cause, not the symptom. Wrapping the crash site in a null check or try/catch hides the real bug. If a temporary guard is needed to make progress, make it loud (log it) and list it in the notes file.
- Use sanitizers (`-fsanitize=address,undefined`, and `thread` for concurrency bugs) regularly. AI-written C/C++ often has lifetime and race bugs that only show up under load.

## 5. Determinism and regression

- Make runs repeatable: fixed random seeds, recorded inputs, fixed timing where possible.
- Keep a small set of **regression checkpoints** (boots to logo, reaches main menu, loads a save, renders a known scene) and re-check them after big changes. Screenshots or trace hashes work as cheap comparisons.
- When something that used to work breaks, use `git bisect` to find the commit. This only works if commits are small, which is one more reason for one-change-one-commit.

## 6. Graphics and shaders

- Translate and validate shaders one at a time. Keep each original/translated pair together with a note on what's verified.
- Use a frame debugger (e.g. RenderDoc) to inspect draw calls instead of guessing from the final image.
- Expect format and coordinate-convention differences (texture formats, depth range, Y-flip, color space). Write down which conventions were chosen and why.

## 7. Version pinning

Converted or recompiled output usually depends on the exact build of the original program and its platform/firmware version. Record which version the work targets, for example by the hash of the user's own file, computed locally. Make the tools check that hash and warn on a mismatch, so a game update doesn't quietly break everything.

## 8. Milestones

"Port the whole game" is not a task an AI can verify. Break it into checkable milestones: loads the executable → reaches main → first frame → title screen → menu input → in-game → stable for 10 minutes. Each milestone should have a clear yes/no check and its own commits.

## 9. Legal and repo hygiene

- **Never commit** game executables, decrypted binaries, encryption keys, firmware, BIOS files, or game assets (models, textures, audio, archives). Tools should take a path to the user's own legally obtained copy and write output outside the repo.
- Add these to `.gitignore` early (common extensions: `.elf .self .sprx .prx .pkg .iso .bin .rpf .pak .nsp .xex .xvc .xvd .msixvc .msix .appx`, plus any output directories).
- Don't paste large chunks of disassembled or decompiled copyrighted code into issues, PRs, or docs.
- Check the license of any code borrowed from other emulators or tools. GPL code can't be copied into a permissively licensed project.
- Dumping, decrypting, DRM circumvention, and working with leaked or pirated builds are out of scope for this skill. A project whose test setup depends on leaked files is also the kind that gets its repo and its contributors' accounts taken down.

## 10. Platform notes: Xbox Series (GDK) targets

Xbox Series consoles use the same CPU architecture as a PC (x86-64), so there's no instruction translation to do. That changes where the bugs are. Vibe coders often assume an x86-to-x86 port is "basically done". It isn't. Nearly all the work is in the platform layer, and that's exactly where AI guesses do the most damage.

- **The stub registry is the project.** Make the list of console-only imports the program uses (system runtime, graphics, audio, input, storage, networking, and so on) and treat implemented/stubbed/missing counts as the real progress bar.
- **Check for a PC equivalent before writing a reimplementation.** Microsoft's GDK is public and much of it is shared with Windows. For each API, look in the public docs to see if a PC version exists and whether its behavior matches. Don't trust the AI's memory of which functions are console-only.
- **The console graphics API isn't the PC one.** The console variant of Direct3D 12 has extensions and behaviors that the PC version lacks. Mark any mapping not backed by public documentation as `guessed`, and validate each one with a frame debugger rather than by eye.
- **Memory and threading assumptions differ.** Fixed core counts and pinning, unified memory, and console-specific allocation behavior can all hide bugs that only show up on PC hardware with different core counts. Run ThreadSanitizer early.
- **Title updates move the target.** Pin the exact build being worked on (by the hash of the user's own copy) and expect updates to shift what's imported and where.
- **Never commit packages or package contents**: `.xvc`, `.xvd`, `.msixvc`, extracted game folders, or anything derived from them that contains game code or assets.
