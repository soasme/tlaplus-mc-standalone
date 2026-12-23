# AGENTS.md

- Read [CONTRIBUTING.md](CONTRIBUTING.md) and run its checks before a commit.
- Build heavy checkers in CI, not on a laptop. Limit a manual run with
  `gh workflow run build.yml -f checkers=tlx -f targets=linux-x86_64`.
- A target is supported once CI has built and smoke-tested it.
