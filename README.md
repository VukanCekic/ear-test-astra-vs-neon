# Which AI agent hears audio better? GPT-6.3 Astra in Codex vs Gemini 4 Neon in Antigravity

11 listening tests, 3 runs per model per test, scored by a script against known answers (13 Dec 2026).
**Astra is far ahead on *when*** (when parts come in, what moves in a synth and how fast). **Neon is level on comparing two
clips**, but its answers depend on which clip comes first: it flagged 9 of 9 changed pairs as different with the original first and
1 of 9 with the changed clip first (Astra 6 of 9 both ways).

This compares each model **through its own agent tool** (Codex's video tool, Antigravity's file reader). A gap can come
from how the tool hands over the audio, not only from the model.

**The page with every answer:** `docs/index.html`, published with GitHub Pages.

| Test | Astra | Neon |
|---|---|---|
| 0 Basic hearing check | 100 % | 65 % |
| 1 Timing (off-grid hits) | 100 % | 50 % |
| 2 Parts entering | 72 % | 17 % |
| 3 Spot the change (A/B) | 67 % | 67 % |
| 4 Describe a patch | 86 % | 70 % |
| 5 Modulation * | 96 % | 47 % |
| 6 Closer + which knob | 92 % | 89 % |
| 7 Effects in an edit bed | 44 % | 11 % |
| 8 Parts in a released song * (audio not shared) | 63 % | 57 % |
| 9 Render check (new vs reference) | 100 % | 67 % |
| 10 Effect type | 100 % | 100 % |

\* The question was first written while testing Astra. Each figure is the mean of 3 runs. The ranges, the prompts and every raw answer are in `docs/data.json`.

## What's here

| Path | What |
|---|---|
| `docs/index.html` | The results page (self-contained; the data is embedded) |
| `docs/data.json` | For every test: the exact prompt, the right answer, how it was scored, and each run's raw answer, score and tools used |
| `clips/` | Every clip the models heard, except test 8's: `.mp3` (what Neon got) and `.mp4` (what Astra got), under the names the harness uses |
| `key/key.json` | The answer key for every clip |
| `scripts/make_clips.py`, `canary.py` | Make the synthetic clips for tests 0-3 (`check_clips.py` checks them before any model listens) |
| `scripts/run.py` | The harness: one fresh folder per run, neutral file names, the same prompt for both models |
| `scripts/score.py` | The scorer |
| `scripts/rescore.py` | Re-scores every answer in `docs/data.json` and checks it against the published score |

## Reproduce it

Needs Python 3.11+ with `pip install -r requirements.txt`, `ffmpeg` on the PATH, and the two agent CLIs signed in: `codex` (Codex CLI) and `agy` (Antigravity CLI; set `AGY` if it is not on the PATH).

```
python scripts/check_clips.py                      # optional: checks the test 0-3 clips against the key
python scripts/run.py plan --stages s0,s1,s2,s3,s4,s5,s6,s7,s9,s10 --reps 3   # s8 left out: its audio is not shared
python scripts/run.py go --jobs 4                  # one fresh folder per run under $EAR_RUNROOT (default ~/ear-runs)
python scripts/score.py                            # scores every answered job
python scripts/rescore.py                          # or: re-score the published answers in docs/data.json, no model calls
```

Model answers vary from run to run, so expect scores near these, not the same numbers.

## How it was run

- **Astra:** `codex exec -s read-only -m gpt-6.3-astra -c model_reasoning_effort=high`, given MP4 files (a black picture plus AAC 192 kbps) and read through its video tool.
- **Neon:** `agy -p --model gemini-4-neon-high --sandbox`, given MP3 files (192 kbps) and read through its file reader. Antigravity's reader gives Gemini only the video frames of an MP4, with no audio, so MP3 is the fair format.
- The same prompt goes to both, apart from the one sentence that names the file type. Each run gets a fresh folder away from the answer key, and no shell, scripts or other files are allowed. Every run's tool log was checked.

## Limits

- There are only 3 runs per test, some tests have only 2 to 6 scored items, and there are no confidence intervals, so only big gaps mean anything.
- Most clips are synthetic.
- The models were tested through their own agent tools as of 13 Dec 2026, not through the raw APIs.
- Test 10 was too easy to separate them.
- Tests 1 and 7 score hits; false alarms are counted but not subtracted. On test 7 about half of what each model reported was not there (precision 49 % Astra, 50 % Neon; F1 0.46 vs 0.18).
- The prompt header names "video_view" as an example tool, which is Codex's tool name.
- On test 0 Neon named the 440 Hz tone C4 and E4 in two of three runs; whether that is the model or how Antigravity passes the audio was not tested. Test 0's tone point is also the default guess.
- Some tests can be scored by guessing: answering every part at 0 s scores 80 % on test 8, and one fixed answer for every patch scores 57 % on test 4.
- Test 1 has only 2 hits per run: 6 of 6 against 3 of 6 is not significant on its own (Fisher exact p ≈ 0.18).
- The tool logs show which tools ran, not that every clip was played in full.
- Three scoring rules were fixed after review, for both models: a rounding error on time tolerances (Neon's test 0 went from 62 to 65 %), word matching in tests 4 and 6 (no score changed), and test 9, where moving a bar one beat late leaves one beat of silence, so "dropout" at that time now counts (Astra 71 → 100 %, Neon 57 → 67 %).
- Most MP4s carry a black video track a few seconds longer than the audio; the audio matches the MP3. `check_clips.py` checks the MP4 audio only.
- The questions for tests 5 and 8 were first written while testing Astra.
- Test 8 can't be reproduced from this repo: it uses an excerpt of a released song, which is not included. Its prompt, answer key and every answer are in `data.json`.
- Tests 4-7, 9 and 10 use clips made with private tools (a synth, an edit bed, and for test 9 an ACE-Step track with a reverb tail added), so they ship as audio files rather than scripts. Tests 0-3 can also be rebuilt from scratch with `make_clips.py` and `canary.py`.
