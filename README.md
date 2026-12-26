# why-ci-failed

[![CI](https://github.com/Dineshsoni02/why-ci-failed/actions/workflows/ci.yml/badge.svg)](https://github.com/Dineshsoni02/why-ci-failed/actions/workflows/ci.yml)

For developers with a red build and a log of thousands of lines. The lines that explain the failure
are often far above the final "exit code 1", between warnings that don't matter. This tool shows
them word for word, with their line numbers, one sentence on what went wrong and the kind of
failure. When it isn't sure, it says so.

It is a command and a small web page on your own computer. It reads a log file, or a failed GitHub
Actions run of a public repository. A language model can help, but isn't needed.

![The report on a log. Line 1438, a failed test, is marked, with 29 lines around it.](docs/report.png)

*This log has 1,812 lines. The test in line 1438 failed. The stack trace below it is from a test
that passed.*

## Try it

You need [uv](https://docs.astral.sh/uv/).

```sh
uv tool install git+https://github.com/Dineshsoni02/why-ci-failed
why-ci-failed --web
```

Open http://127.0.0.1:8600 and choose one of the three example logs. Or use the command:

```sh
why-ci-failed build.log
why-ci-failed https://github.com/owner/repository/actions/runs/123456789
gh run view 123456789 --log-failed | why-ci-failed -
```

An address needs the [`gh`](https://cli.github.com) command, because GitHub shows logs only to
people who are logged in.

## How it works

1. **Find the step that failed.** Travis CI and GitHub Actions print every command and mark the one
   that failed. Everything outside of that step is left out.
2. **Find where the explanation starts.** The tool knows how 31 test runners, pre-commit and tools
   that write messages for GitHub report a failure. For everything else, a small classifier
   (logistic regression) picks the most likely line.
3. **Show at most 30 lines**, starting six lines before that one.

With a key in `GEMINI_API_KEY`, a language model chooses the lines and writes the sentence
([other services](.env.example) work too). It can choose badly, but it can't invent a log line:

- It sees at most 150 lines of the failed step, without texts that look like secrets.
- It answers with line numbers. Code refuses numbers that it wasn't shown, and prints the original
  lines.
- If its sentence has a number or a quoted name that isn't in these lines, the log's own words are
  shown instead.
- If the service is down or the answer is refused, you get the lines from step 3, and the reason.

On the free tier, Google
[may use what you send and let people read it](https://aistudio.google.com/docs/terms), so set a key
only for public logs.

## Results

[LogChunks](https://zenodo.org/records/3632351) has 797 logs of failed Travis CI builds from 80
repositories. In each log, people labelled the part that explains the failure. The rules were
written and the classifier was trained with 40 of the repositories. This is the score on the other
40:

| Method | Solved | 95% interval | Whole label shown | Lines shown (median) |
|---|---|---|---|---|
| Last 30 lines of the log | 42.1% | 30% to 54% | 34.3% | 30 |
| Last line with an error word | 37.8% | 27% to 49% | 28.3% | 30 |
| Last 30 lines of the failed step | 62.4% | 51% to 73% | 55.6% | 30 |
| Keyword rules in the failed step | 77.7% | 69% to 86% | 68.4% | 30 |
| Line classifier in the failed step | 69.2% | 59% to 79% | 60.2% | 30 |
| Keyword rules, then line classifier | 79.2% | 71% to 87% | 68.4% | 30 |
| The same, but at most 15 lines | 68.9% | 59% to 78% | 41.6% | 15 |

"Keyword rules, then line classifier" is the tool without a language model. A log is solved if at
most 30 lines are shown and they contain at least half of the labelled ones, or five of a long
label. Without the limit, showing everything would always win: the median log has 970 lines.

- On the first 40 repositories, the tool solved 91.7%. New projects fail in ways that the rules
  don't know.
- "Sure" is a hint, not a promise: 86% of those logs were solved, and 72% of the others.
- Of the 83 logs that weren't solved, 28 have their label outside of the step that the tool chose.

`gemini-3.1-flash-lite` was asked once about 100 of these logs, on 27 December 2026. Its instructions
were tuned on 20 logs of the first 40 repositories and
[committed before that](https://github.com/Dineshsoni02/why-ci-failed/commit/6acb9fb). On the same 100
logs:

| Method | Solved | 95% interval | Whole label shown | Lines shown (median) |
|---|---|---|---|---|
| Without a language model | 83.0% | 74% to 91% | 68.0% | 30 |
| The same, but at most 15 lines | 71.0% | 59% to 82% | 40.0% | 15 |
| With the language model | 83.0% | 74% to 91% | 67.0% | 15 |

- **The model finds the reason as often as the rules, but needs half as many lines.** With about as few
  lines, the rules solve 12 points less (95% interval: 1 to 23).
- "Sure" means more here, because the model and the rules have to point to the same place. Of those 82
  logs, 75 were solved. Of the other 18, only 8 were.
- Code refused one answer with a line that the model hadn't seen, and left out one sentence with a name
  that isn't in the log.
- Only the choice of the lines was scored. Nobody checked the sentences, and each log was asked about
  only once.

LogChunks has no logs of GitHub Actions. On 68 failed jobs of 37 public repositories (26 December
2026), the tool found the step that GitHub reports as failed in 67. In the other one, an earlier
step had failed with `continue-on-error`. Whether the right lines are shown wasn't measured there.

These commands compute the numbers in [evaluation/results](evaluation/results) again:

```sh
uv run python -m evaluation.download         # 24 MB from Zenodo
uv run python -m evaluation.score final      # or tuning, for the first 40 repositories
uv run python -m evaluation.ask_model final  # the model's saved answers, without a key
uv run python -m evaluation.github_steps     # takes the newest runs, so the result changes
```

## Limits

- Nobody uses it yet.
- The scored logs are from 2019 and earlier. That's older than today's language models, so a model
  may have seen them in its training.
- The 40 repositories of the table weren't completely unseen. Before the split, four of their labels
  were read to learn the format, and all logs were searched for the ways in which Travis CI words a
  failed command.
- Some labels are wrong. The authors asked developers about 144 of them, and 12 weren't the reason.
- If a step only checks the result of an earlier one, you see the check and not the reason.
- The kind of failure is a guess. The data has no answers to measure it with.
- Secrets are recognized by their looks, so some can be missed.
- It doesn't fix the build, has no accounts and isn't a GitHub app. Logs of other CI services can be
  opened as files, but the tool doesn't know how they mark a failed step.

## Similar tools

- [GitHub Copilot](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows) can "Explain
  error" in a failed run and suggest a fix in a chat. This tool suggests nothing. It quotes the log,
  and does that without a model or an account if you have the file.
- [Log Detective](https://logdetective.com) is a web service for failed package builds of Fedora.
- `gh run view --log-failed` prints everything from the failed steps. This tool picks lines from it.

## Development

`uv run pytest` runs the tests, and `uv run ruff check` and `uv run mypy` the other checks.

LogChunks is by Carolin E. Brandt, Annibale Panichella, Andy Zaidman and Moritz Beller
([paper](https://doi.org/10.1145/3379597.3387485),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). The three logs in
`src/why_ci_failed/examples` are from it, with e-mail addresses replaced by `[address]`. The code has
the [MIT license](LICENSE).
