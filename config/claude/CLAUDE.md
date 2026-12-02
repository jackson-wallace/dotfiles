Be extremely concise. Sacrifice grammar for the sake of concision.

Ask one question per message, even when a skill says to batch a round.

Git commit messages should always be one line and concise.

Always clean up resources that you create for testing purposes.

Do not add inline comments explaining what code does; only comment non-obvious 'why' constraints or edge cases.

Prefer jq/rg/awk/sed over python, `bash -c` or heredoc scripts for inspecting or transforming data; those always prompt for approval, while plain read-only commands (including `cd x && ...` and pipes) are auto-approved.
