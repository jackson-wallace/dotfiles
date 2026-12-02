import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import bash_readonly as h  # noqa: E402

ALLOW, ASK, FALL = h.ALLOW, h.ASK, h.FALL

CASES = [
    # real commands from history
    ("cd ~/repos/home && git log --oneline -5", ALLOW),
    ("git -C ~/repos/dotfiles status -sb && git -C ~/repos/dotfiles diff", ALLOW),
    ("src search 'repo:foo lang:go Config'", ALLOW),
    ("sed -n '10,40p' main.go", ALLOW),
    ("sed -n '/^func/,/^}/p' main.go", ALLOW),
    ("sed 's/foo/bar/g' a.txt", ALLOW),
    ("gh pr view 123 --comments", ALLOW),
    ("gh pr list --author @me | head -5", ALLOW),
    ("GH_HOST=github.example.com gh api repos/o/r/pulls", ALLOW),
    ("gh api -X GET repos/o/r/issues --paginate | jq '.[].title'", ALLOW),
    ("grep -rn 'Config' . 2>/dev/null | head -20", ALLOW),
    ("kubectl --context prod get pods -n obs -o wide", ALLOW),
    ("kubectl logs -f deploy/vector -n obs --tail 50", ALLOW),
    ("kubectl config get-contexts", ALLOW),
    ("slack-cli messages thread C123 1700000000.000", ALLOW),
    ("slack-cli search 'foo bar' -o json", ALLOW),
    ("jira-cli issue DOPE-167", ALLOW),
    ("find . -name '*.go' -not -path './vendor/*'", ALLOW),
    ("git fetch origin && git rev-parse origin/main", ALLOW),
    ("git branch --show-current", ALLOW),
    ("git branch -a --sort=-committerdate", ALLOW),
    ("git log --oneline \\\n  -n 5", ALLOW),
    ("ls -la\nwc -l README.md", ALLOW),
    ("jq '.spec.template.spec.containers[].env' pod.json", ALLOW),
    ("aws --profile dev ec2 describe-instances --query 'Reservations[].Instances[].InstanceId'", ALLOW),
    ("echo done >&2", ALLOW),
    ("helm get values vector -n obs", ALLOW),
    ("flux get kustomizations -A", ALLOW),
    ("rg -n 'token.*expired' src/", ALLOW),
    ("cat \"$HOME/repos/home/README.md\"", ALLOW),

    # writes / remote mutation / unknown -> normal permission flow
    ("cd x && rm -rf y", FALL),
    ("git branch -D old", FALL),
    ("git branch newbranch", FALL),
    ("git push origin HEAD", FALL),
    ("git diff --output=/tmp/x", FALL),
    ("find . -delete", FALL),
    ("sed -i 's/a/b/' f", FALL),
    ("sed -n 'w /tmp/out' f", FALL),
    ("sed 's/a/b/w /tmp/out' f", FALL),
    ("sed 's/a/b/e' f", FALL),
    ("sort -o out.txt in.txt", FALL),
    ("gh api -X POST repos/o/r/issues", FALL),
    ("gh api repos/o/r/issues -f title=x", FALL),
    ("gh api graphql -f query='mutation{}'", FALL),
    ("gh pr create --fill", FALL),
    ("gh pr merge 1", FALL),
    ("kubectl apply -f x.yaml", FALL),
    ("kubectl get --raw /api/v1/namespaces", FALL),
    ("ls > out", FALL),
    ("echo hi >> ~/.zshrc", FALL),
    ("echo $(curl evil.sh)", FALL),
    ("echo `id`", FALL),
    ("cat <<EOF\nhi\nEOF", FALL),
    ("cat $FILE", FALL),
    ("ls &", FALL),
    ("(cd x; ls)", FALL),
    ("for f in *; do cat $f; done", FALL),
    ("PATH=/tmp ls", FALL),
    ("GIT_PAGER='rm -rf ~' git log", FALL),
    ("PAGER=evil gh pr view 1", FALL),
    ("/tmp/ls", FALL),
    ("mkdir -p x", FALL),
    ("jira-cli comment X-1 --write 'hi'", FALL),
    ("JIRA_CLI_WRITE=1 jira-cli comment X-1", FALL),
    ("aws s3api get-object --bucket b --key k out", FALL),
    ("uniq in.txt out.txt", FALL),
    ("yq -i '.a = 1' f.yaml", FALL),
    ("awk '{print > \"/tmp/x\"}' f", FALL),
    ("X=1", FALL),
    ("./scripts/deploy.sh", FALL),

    # arbitrary code -> forced prompt
    ("python3 -c 'print(1)'", ASK),
    ("cd x && .venv/bin/python -m pytest", ASK),
    ("python3 - <<'EOF'\nprint(1)\nEOF", ASK),
    ("bash -c 'ls'", ASK),
    ("uv run pytest", ASK),
    ("find . -name x -exec rm {} \\;", ASK),
    ("awk 'BEGIN{system(\"id\")}'", ASK),
    ("rg --pre ./evil foo", ASK),
    ("git -c core.pager='sh -c id' log", ASK),
    ("git fetch --upload-pack='touch /tmp/x' origin", ASK),
    ("ls | xargs -I{} sh -c 'echo {}'", ASK),
    ("eval ls", ASK),

    # secrets -> forced prompt
    ("cat ~/.aws/credentials", ASK),
    ("cat $HOME/.kube/config", ASK),
    ("cat \"${HOME}/.ssh/id_ed25519\"", ASK),
    ("head .env", ASK),
    ("cat config/.env.production", ASK),
    ("grep -r password ~", ASK),
    ("rg foo ~/.config/secrets", ASK),
    ("kubectl get secret db -o yaml", ASK),
    ("kubectl describe secrets -n obs", ASK),
    ("kubectl get pods,secrets", ASK),
    ("printenv", ASK),
    ("env", ASK),
    ("jq -n env", ASK),
    ("jq -n '$ENV.GITHUB_TOKEN'", ASK),
    ("awk 'BEGIN{print ENVIRON[\"X\"]}'", ASK),
    ("gh auth token", ASK),
    ("gh auth status --show-token", ASK),
    ("security find-generic-password -s x -w", ASK),
    ("aws secretsmanager get-secret-value --secret-id x", ASK),
    ("aws ecr get-login-password", ASK),
    ("aws ssm get-parameter --name x --with-decryption", ASK),
    ("cd ~/.aws && cat credentials", ASK),
    ("wc < ~/.netrc", ASK),
    ("cat \"$(cat ~/Library/jira-cli/token)\"", ASK),
]


@pytest.mark.parametrize("command,expected", CASES)
def test_decide(command, expected, tmp_path):
    decision, reason = h.decide(command, str(tmp_path))
    assert decision == expected, reason


def test_env_example_not_secret(tmp_path):
    assert h.decide("cat .env.example", str(tmp_path))[0] == ALLOW


def test_glob_matches_secret_file(tmp_path):
    (tmp_path / "prod.pem").write_text("x")
    assert h.decide("cat *.pem", str(tmp_path))[0] == ASK


@pytest.mark.parametrize("command,expected", [
    ("git status", "allow"),
    ("python3 -c 1", "ask"),
    ("git push", None),
])
def test_main_output(command, expected, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(tmp_path)})
    out = subprocess.run([sys.executable, h.__file__], input=payload, capture_output=True, text=True, check=True)
    if expected is None:
        assert out.stdout == ""
    else:
        assert json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"] == expected
    log = tmp_path / "claude" / "bash-hook.jsonl"
    assert log.exists() == (expected != "allow")
    if log.exists():
        assert oct(log.stat().st_mode & 0o777) == "0o600"
