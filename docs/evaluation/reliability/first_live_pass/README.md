# First live pass (kept as evidence, not as the result)

The first Mission 05A live pass, 2026-12-23, qwen2.5:7b on local Ollama,
offline and Snowflake. It is kept because it found three understanding
defects (RG-10, RG-18, RG-19, fixed in commit `468896c`), and is not the
reported result, for two recorded reasons:

- The repeat runs were meant to be saved with a `_run2` suffix. The shell
  passed `--tag run2` as one argument, so each repeat overwrote its first
  run. The JSON files here are therefore the second run of each suite. The
  first runs survive only as the printed summaries in `run_log.txt`.
- Source files changed while the pass was running, and the run config then
  recorded the commit at the end of a run rather than at its start. The
  `config.commit` in these files is not reliable; for example
  `live_regression_run_offline.json` says `468896c` but answered RG-19 with
  the earlier code.

Both are fixed: the config is captured before a run starts and includes
whether the source tree had uncommitted changes, and the reported runs were
made at one commit with no edits during the runs (see `../REPORT.md`).
