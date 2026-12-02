"""PreToolUse hook: auto-approve read-only Bash, force a prompt for arbitrary code and secret reads.

Decisions:
  allow  every segment is a known read-only command with safe flags
  ask    something runs arbitrary code or reads secrets; overrides project allow rules
  (none) anything else, including anything we can't parse; normal permission rules apply
"""

import fnmatch
import glob
import json
import os
import re
import sys
import time

HOME = os.path.expanduser("~")
STATE_DIR = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.join(HOME, ".local", "state"), "claude")
LOG_PATH = os.path.join(STATE_DIR, "bash-hook.jsonl")
LOG_MAX_BYTES = 5 * 1024 * 1024

ALLOW = "allow"
ASK = "ask"
FALL = "fall"

SECRET_DIRS = [
    "~/.aws", "~/.kube", "~/.ssh", "~/.gnupg", "~/.config/secrets", "~/.tsh",
    "~/.config/gh/hosts.yml", "~/.docker/config.json", "~/.netrc", "~/.npmrc",
]
SECRET_NAMES = [".env", ".env.*", "*.pem", "*.key", "*credentials*", "*secret*", "*token*"]
SECRET_NAME_EXCEPTIONS = [".env.example", ".env.sample", ".env.template"]

INTERPRETERS = re.compile(
    r"^(python[\d.]*|bash|sh|zsh|dash|ksh|fish|node|deno|bun|perl|ruby|php|lua|osascript"
    r"|eval|exec|source|\.|npx|uvx)$"
)
# env vars that make an otherwise read-only command load or run other code
DANGEROUS_ENV = re.compile(
    r"^(PATH|IFS|ENV|SHELL.*|BASH_.*|LD_.*|DYLD_.*|PYTHON.*|NODE_.*|PERL.*|RUBY.*|GIT_.*|LESS.*"
    r"|.*PAGER.*|.*EDITOR.*|VISUAL|PROMPT_COMMAND|.*_COMMAND|.*_PROGRAM|.*_EXEC.*|JIRA_CLI_WRITE)$"
)


class Unparseable(Exception):
    pass


class Word:
    def __init__(self):
        self.text = ""
        self.dynamic = False
        self.glob = False
        self.quote_at: int | None = None

    def is_assignment(self):
        m = re.match(r"[A-Za-z_][A-Za-z0-9_]*=", self.text)
        return bool(m) and (self.quote_at is None or self.quote_at >= m.end())


def tokenize(cmd):
    tokens = []
    word = None
    i, n = 0, len(cmd)

    def cur():
        nonlocal word
        if word is None:
            word = Word()
        return word

    def end():
        nonlocal word
        if word is not None:
            tokens.append(word)
            word = None

    def dollar(i, w):
        nxt = cmd[i + 1] if i + 1 < n else ""
        if nxt in ("(", "'"):
            raise Unparseable("command substitution or $'' quoting")
        if nxt == "{":
            close = cmd.find("}", i)
            if close < 0:
                raise Unparseable("unterminated ${")
            name = cmd[i + 2:close]
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                raise Unparseable("parameter expansion")
            var(name, w)
            return close + 1
        m = re.match(r"[A-Za-z_][A-Za-z0-9_]*|[0-9?#@*!$-]", cmd[i + 1:])
        if m:
            var(m.group(0), w)
            return i + 1 + m.end()
        w.text += "$"
        return i + 1

    def var(name, w):
        if name == "HOME":
            w.text += HOME
        else:
            w.dynamic = True
            w.text += "$" + name

    while i < n:
        c = cmd[i]
        if c == "\\":
            if i + 1 < n and cmd[i + 1] == "\n":
                i += 2
                continue
            if i + 1 >= n:
                raise Unparseable("trailing backslash")
            cur().text += cmd[i + 1]
            i += 2
        elif c in " \t":
            end()
            i += 1
        elif c == "\n":
            end()
            tokens.append(";")
            i += 1
        elif c == "#" and word is None:
            nl = cmd.find("\n", i)
            i = n if nl < 0 else nl
        elif c == "'":
            close = cmd.find("'", i + 1)
            if close < 0:
                raise Unparseable("unterminated quote")
            w = cur()
            if w.quote_at is None:
                w.quote_at = len(w.text)
            w.text += cmd[i + 1:close]
            i = close + 1
        elif c == '"':
            w = cur()
            if w.quote_at is None:
                w.quote_at = len(w.text)
            i += 1
            while True:
                if i >= n:
                    raise Unparseable("unterminated quote")
                d = cmd[i]
                if d == '"':
                    i += 1
                    break
                if d == "`":
                    raise Unparseable("backticks")
                if d == "\\" and i + 1 < n and cmd[i + 1] in '$`"\\\n':
                    w.text += cmd[i + 1]
                    i += 2
                elif d == "$":
                    i = dollar(i, w)
                else:
                    w.text += d
                    i += 1
        elif c == "`":
            raise Unparseable("backticks")
        elif c == "$":
            i = dollar(i, cur())
        elif c == "~" and word is None and (i + 1 == n or cmd[i + 1] in "/ \t\n;|&"):
            cur().text += HOME
            i += 1
        elif c in "|&;<>()":
            fd = None
            if c in "<>" and word is not None and word.quote_at is None and word.text.isdigit():
                fd = word.text
                word = None
            end()
            op = next(cand for cand in ("&>>", "||", "|&", "&&", "&>", ";;", ">>", ">&", ">|", "<<", "<&", "<>",
                                        "<(", ">(", "|", "&", ";", ">", "<", "(", ")") if cmd.startswith(cand, i))
            if op in ("|&", ";;", "<<", "<>", "<(", ">(", "(", ")", "&"):
                raise Unparseable(f"unsupported operator {op}")
            tokens.append(op if fd is None else (fd, op))
            i += len(op)
        else:
            w = cur()
            if c in "*?[":
                w.glob = True
            w.text += c
            i += 1
    end()
    return tokens


REDIRECTS = {">", ">>", ">|", "&>", "&>>", ">&", "<", "<&"}


def segments(tokens):
    segs, words, redirs = [], [], []
    it = iter(tokens)
    for t in it:
        if isinstance(t, Word):
            words.append(t)
            continue
        fd, op = t if isinstance(t, tuple) else (None, t)
        if op in REDIRECTS:
            target = next(it, None)
            if not isinstance(target, Word):
                raise Unparseable("redirect without target")
            redirs.append((op, target))
        else:
            segs.append((words, redirs))
            words, redirs = [], []
    segs.append((words, redirs))
    return [s for s in segs if s[0] or s[1]]


def resolve(path, cwd):
    return os.path.realpath(os.path.join(cwd, os.path.expanduser(path)))


SECRET_DIRS_REAL = [os.path.realpath(os.path.expanduser(p)) for p in SECRET_DIRS]


def in_secret_dir(real, recursive):
    for s in SECRET_DIRS_REAL:
        if real == s or real.startswith(s + os.sep):
            return True
        if recursive and s.startswith(real.rstrip(os.sep) + os.sep):
            return True
    return False


def secret_name(path):
    base = os.path.basename(path.rstrip("/"))
    return base not in SECRET_NAME_EXCEPTIONS and any(fnmatch.fnmatch(base, p) for p in SECRET_NAMES)


def secret_path(arg, cwd, recursive):
    real = resolve(arg, cwd)
    if any(ch in arg for ch in "*?["):
        # regex-looking patterns (rg 'token.*') only count by name if the glob actually matches files
        if in_secret_dir(real, recursive):
            return True
        try:
            matches = glob.glob(os.path.join(cwd, os.path.expanduser(arg)))
        except re.error:  # regex args like '[s-g]' aren't valid globs
            return False
        return any(in_secret_dir(resolve(m, cwd), recursive) or secret_name(m) for m in matches)
    if not (arg.startswith((".", "/")) or "/" in arg or os.path.exists(real)):
        return False
    return in_secret_dir(real, recursive) or secret_name(arg)


def short_flag(args, letters):
    return any(re.match(r"^-[A-Za-z0-9]*[" + letters + "]", a) and not a.startswith("--") for a in args)


def long_flag(args, *names):
    return any(a == n or a.startswith(n + "=") for a in args for n in names)


# Checkers return (decision, reason). Arbitrary code or secrets -> ASK; writes or unknown -> FALL.

def any_args(args, ctx):
    return ALLOW, ""


def check_cd(args, ctx):
    if len(args) > 1 or args == ["-"]:
        return FALL, "cd form"
    ctx["cwd"] = resolve(args[0], ctx["cwd"]) if args else HOME
    return ALLOW, ""


def check_sort(args, ctx):
    if short_flag(args, "o") or long_flag(args, "--output", "--compress-program"):
        return FALL, "sort writes a file"
    return ALLOW, ""


def check_uniq(args, ctx):
    if len([a for a in args if not a.startswith("-")]) > 1:
        return FALL, "uniq writes a file"
    return ALLOW, ""


def check_tree(args, ctx):
    return (FALL, "tree writes a file") if short_flag(args, "o") else (ALLOW, "")


def check_rg(args, ctx):
    return (ASK, "rg --pre runs a program") if long_flag(args, "--pre") else (ALLOW, "")


def check_jq(args, ctx):
    if any(re.search(r"(?<![.\w$])env\b|\$ENV", a) for a in args):
        return ASK, "jq reads environment"
    return ALLOW, ""


def check_yq(args, ctx):
    if short_flag(args, "i") or long_flag(args, "--inplace"):
        return FALL, "yq -i writes a file"
    if any(re.search(r"(?<![.\w])(str)?env\(|\$ENV", a) for a in args):
        return ASK, "yq reads environment"
    if any(re.search(r"(?<![.\w])load", a) for a in args):
        return FALL, "yq load reads other files"
    return ALLOW, ""


SED_ADDR = r"(?:\d+|\$|/[^/]*/)(?:,(?:\d+|\$|/[^/]*/|\+\d+))?"
SED_CMD = r"(?:[pdq=]|s(?P<d>[^\w\s\\])(?:(?!(?P=d)).)*(?P=d)(?:(?!(?P=d)).)*(?P=d)[gpiI\d]*)"
SED_SCRIPT = re.compile(rf"\s*(?:{SED_ADDR})?\s*{SED_CMD}\s*")


def check_sed(args, ctx):
    scripts, files = [], []
    it = iter(args)
    for a in it:
        if a in ("-e", "--expression"):
            scripts.append(next(it, ""))
        elif a.startswith("--expression="):
            scripts.append(a.split("=", 1)[1])
        elif a in ("-n", "-E", "-r", "-s", "-u", "-z", "--quiet", "--silent", "--regexp-extended") or a == "-nE":
            continue
        elif a.startswith("-"):
            return FALL, f"sed flag {a}"
        else:
            files.append(a)
    if not scripts and files:
        scripts.append(files.pop(0))
    for s in scripts:
        for part in s.split(";"):
            if part.strip() and not SED_SCRIPT.fullmatch(part):
                return FALL, "sed script not provably read-only"
    return ALLOW, ""


def check_find(args, ctx):
    if any(a in ("-exec", "-execdir", "-ok", "-okdir") for a in args):
        return ASK, "find -exec runs a program"
    if any(a in ("-delete", "-fprint", "-fprint0", "-fprintf", "-fls") for a in args):
        return FALL, "find writes or deletes"
    return ALLOW, ""


def check_awk(args, ctx):
    prog = None
    it = iter(args)
    for a in it:
        if a in ("-F", "-v"):
            next(it, None)
        elif a.startswith("-f") or a.startswith("--"):
            return FALL, "awk program file or long flag"
        elif a.startswith("-"):
            continue
        else:
            prog = a
            break
    if prog is None:
        return FALL, "awk without program"
    if re.search(r"\bsystem\b|\|", prog):
        return ASK, "awk runs a program"
    if "ENVIRON" in prog:
        return ASK, "awk reads environment"
    if ">" in prog or "getline" in prog:
        return FALL, "awk may write or read files"
    return ALLOW, ""


def check_security(args, ctx):
    if args and (re.match(r"find-.*-password$", args[0]) or args[0].startswith("dump-")):
        return ASK, "keychain secret"
    return FALL, "security"


GIT_ANY = {"status", "diff", "log", "show", "blame", "rev-parse", "ls-files", "ls-remote", "fetch", "shortlog",
           "describe", "merge-base", "cat-file", "rev-list", "grep", "show-ref", "name-rev", "for-each-ref"}
GIT_LIST_FLAGS = {"-a", "-r", "-v", "-vv", "-l", "--list", "--all", "--remotes", "--show-current", "-n",
                  "--merged", "--no-merged", "--contains", "--no-contains", "--points-at", "--format", "--sort"}
GIT_LIST_VALUE_FLAGS = {"--merged", "--no-merged", "--contains", "--no-contains", "--points-at", "--format", "--sort"}


def check_git(args, ctx):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        a = args[i]
        if a == "-C" and i + 1 < len(args):
            ctx["cwd"] = resolve(args[i + 1], ctx["cwd"])
            i += 2
        elif a in ("--no-pager", "-P"):
            i += 1
        elif a in ("-c", "--config-env") or a.startswith("-c"):
            return ASK, "git -c can run arbitrary programs"
        else:
            return FALL, f"git global flag {a}"
    if i >= len(args):
        return FALL, "bare git"
    sub, rest = args[i], args[i + 1:]
    if long_flag(rest, "--upload-pack", "--receive-pack", "--exec", "--open-files-in-pager") or (
            sub == "grep" and any(a.startswith("-O") for a in rest)):
        return ASK, "git runs a program"
    if long_flag(rest, "--output"):
        return FALL, "git --output writes a file"
    if sub in GIT_ANY:
        return ALLOW, ""
    if sub in ("branch", "tag"):
        listing = any(a in ("-l", "--list", "--show-current") for a in rest)
        skip = False
        for a in rest:
            if skip:
                skip = False
            elif a.split("=", 1)[0] in GIT_LIST_FLAGS:
                skip = a in GIT_LIST_VALUE_FLAGS
            elif not (listing and not a.startswith("-")):
                return FALL, f"git {sub} {a}"
        return ALLOW, ""
    if sub == "stash" and rest[:1] in (["list"], ["show"]):
        return ALLOW, ""
    if sub == "remote" and (not rest or rest == ["-v"] or rest[:1] == ["get-url"]):
        return ALLOW, ""
    if sub == "config" and rest[:1] in (["--get"], ["--get-all"], ["--get-regexp"], ["--list"], ["-l"], ["get"]):
        return ALLOW, ""
    if sub == "reflog" and (not rest or rest[0] == "show" or rest[0].startswith("-")):
        return ALLOW, ""
    return FALL, f"git {sub}"


GH_ALLOWED = {
    "pr": {"view", "diff", "list", "checks", "status"},
    "issue": {"view", "list", "status"},
    "run": {"view", "list"},
    "repo": {"view", "list"},
    "release": {"view", "list"},
    "workflow": {"view", "list"},
    "search": None,
    "status": None,
}


def check_gh(args, ctx):
    if not args:
        return FALL, "bare gh"
    group, sub = args[0], args[1] if len(args) > 1 else None
    if group == "auth":
        if sub == "token" or long_flag(args, "--show-token") or short_flag(args[2:], "t"):
            return ASK, "gh auth token"
        return (ALLOW, "") if sub == "status" else (FALL, "gh auth")
    if group == "api":
        return check_gh_api(args[1:])
    if group in GH_ALLOWED and (GH_ALLOWED[group] is None or sub in GH_ALLOWED[group]):
        return ALLOW, ""
    return FALL, f"gh {group} {sub or ''}".strip()


def check_gh_api(args):
    it = iter(args)
    for a in it:
        if a in ("-X", "--method"):
            if next(it, "").upper() != "GET":
                return FALL, "gh api non-GET"
        elif m := re.match(r"^(-X|--method=)(.+)$", a):
            if m.group(2).upper() != "GET":
                return FALL, "gh api non-GET"
        elif re.match(r"^(-f|-F|--field|--raw-field|--input)", a):
            return FALL, "gh api with body"
        elif a in ("-H", "--header"):
            if "method" in next(it, "").lower():
                return FALL, "gh api method override"
        elif a.startswith(("-H", "--header=")) and "method" in a.lower():
            return FALL, "gh api method override"
        elif a == "graphql":
            return FALL, "gh api graphql"
    return ALLOW, ""


KUBE_VALUE_FLAGS = {"-n", "--namespace", "--context", "--cluster", "--kubeconfig", "--user", "-l", "--selector",
                    "-o", "--output", "-c", "--container", "--since", "--tail", "--field-selector", "-f",
                    "--filename", "--sort-by", "--request-timeout", "--as", "--as-group", "-L",
                    "--label-columns", "--template", "--since-time", "--max-log-requests"}
KUBE_VERBS = {"get", "describe", "logs", "top", "explain", "api-resources", "api-versions", "version", "events"}


def check_kubectl(args, ctx):
    positional, it = [], iter(args)
    for a in it:
        if a in KUBE_VALUE_FLAGS:
            next(it, None)
        elif not a.startswith("-"):
            positional.append(a)
    if any(p.lower() in ("secret", "secrets") or p.lower().startswith(("secret/", "secrets/", "secret.", "secrets."))
           or re.search(r"(^|,)secrets?(,|$)", p.lower()) for p in positional):
        return ASK, "kubernetes secret"
    if not positional:
        return FALL, "bare kubectl"
    verb = positional[0]
    if long_flag(args, "--raw"):
        return FALL, "kubectl --raw"
    if verb in KUBE_VERBS:
        return ALLOW, ""
    if verb == "config" and positional[1:2] in (["get-contexts"], ["current-context"]):
        return ALLOW, ""
    if verb == "cluster-info" and "dump" not in positional:
        return ALLOW, ""
    return FALL, f"kubectl {verb}"


def subcommand_checker(allowed, value_flags=(), forbidden_flags=()):
    """allowed maps first positional -> set of allowed second positionals, or None for any."""
    def check(args, ctx):
        if long_flag(args, *forbidden_flags):
            return FALL, f"forbidden flag {forbidden_flags}"
        positional, it = [], iter(args)
        for a in it:
            if a in value_flags:
                next(it, None)
            elif not a.startswith("-"):
                positional.append(a)
        if not positional or positional[0] not in allowed:
            return FALL, f"subcommand {positional[:1]}"
        subs = allowed[positional[0]]
        if subs is None or positional[1:2] and positional[1] in subs:
            return ALLOW, ""
        return FALL, f"subcommand {positional[:2]}"
    return check


AWS_SECRET_OP = re.compile(r"password|token|secret|credential|key|decrypt")


def check_aws(args, ctx):
    positional, it = [], iter(args)
    for a in it:
        if a in ("--profile", "--region", "--output", "--query", "--endpoint-url", "--color",
                 "--cli-read-timeout", "--cli-connect-timeout", "--max-items", "--page-size", "--starting-token"):
            next(it, None)
        elif not a.startswith("-"):
            positional.append(a)
    if len(positional) < 2:
        return FALL, "aws form"
    service, op = positional[0], positional[1]
    if service in ("secretsmanager", "sts") or (service == "ssm" and op.startswith("get-parameter")):
        return ASK, f"aws {service} {op} reveals secrets"
    if service == "s3" and op == "ls":
        return ALLOW, ""
    if service == "s3api" and op.startswith("get-object"):
        return FALL, "s3api get-object writes a file"
    if not op.startswith(("describe-", "list-", "get-")):
        return FALL, f"aws {service} {op}"
    if AWS_SECRET_OP.search(op):
        return ASK, f"aws {op} reveals secrets"
    return ALLOW, ""


def check_uv(args, ctx):
    return (ASK, "uv run executes code") if args[:1] in (["run"], ["tool"]) else (FALL, "uv")


def check_env(args, ctx):
    return (ASK, "env prints environment") if not args else (FALL, "env with command")


SLACK_VALUE_FLAGS = ("-o", "--output", "--profile", "--timeout", "--user-format")

CHECKERS = {
    **{c: any_args for c in ("ls", "cat", "head", "tail", "wc", "which", "file", "stat", "du", "grep", "cut",
                             "diff", "basename", "dirname", "realpath", "echo", "pwd", "true")},
    "cd": check_cd,
    "sort": check_sort,
    "uniq": check_uniq,
    "tree": check_tree,
    "rg": check_rg,
    "jq": check_jq,
    "yq": check_yq,
    "sed": check_sed,
    "find": check_find,
    "awk": check_awk,
    "git": check_git,
    "gh": check_gh,
    "kubectl": check_kubectl,
    "aws": check_aws,
    "uv": check_uv,
    "env": check_env,
    "printenv": lambda args, ctx: (ASK, "printenv prints environment"),
    "security": check_security,
    "src": subcommand_checker({"search": None, "version": None}),
    "slack-cli": subcommand_checker(
        {"messages": {"list", "reactions", "show", "thread"}, "search": None, "resolve": None,
         "users": {"info", "list"}, "conversations": {"list"}, "version": None},
        value_flags=SLACK_VALUE_FLAGS),
    "jira-cli": subcommand_checker(
        {c: None for c in ("status", "me", "search", "issue", "projects", "boards", "sprint", "transitions",
                           "tree", "fields", "version")},
        value_flags=("-o", "--output", "--host"), forbidden_flags=("--write",)),
    "flux": subcommand_checker({c: None for c in ("get", "logs", "tree", "version", "stats")},
                               value_flags=("-n", "--namespace", "--context", "--kubeconfig")),
    "helm": subcommand_checker(
        {"list": None, "ls": None, "status": None, "history": None, "version": None, "show": None,
         "search": None, "get": {"values", "manifest", "notes", "all", "hooks", "metadata"}},
        value_flags=("-n", "--namespace", "--kube-context", "--kubeconfig", "-o", "--output")),
}

RECURSIVE = {"grep", "rg", "find", "tree", "du", "ls"}
WRAPPERS = {"xargs", "timeout", "nice", "nohup", "sudo", "env", "time", "watch", "parallel", "command", "builtin"}
SECRET_CHECK_SKIP_VALUE = {"--kubeconfig"}


def check_segment(words, redirs, ctx):
    for op, target in redirs:
        if op in (">", ">>", ">|", "&>", "&>>"):
            if target.text != "/dev/null" or target.dynamic:
                return FALL, "write redirect"
        elif op == ">&":
            if target.text not in ("1", "2"):
                return FALL, "write redirect"
        elif op == "<":
            if target.dynamic:
                return FALL, "dynamic input redirect"
            if secret_path(target.text, ctx["cwd"], False):
                return ASK, "reads secret path"
        else:
            return FALL, f"redirect {op}"

    i = 0
    while i < len(words) and words[i].is_assignment():
        name = words[i].text.split("=", 1)[0]
        if DANGEROUS_ENV.match(name):
            return FALL, f"env var {name}"
        i += 1
    words = words[i:]
    if not words:
        return FALL, "bare assignment"

    cmd = words[0]
    if cmd.dynamic or cmd.glob:
        return FALL, "dynamic command name"
    name = os.path.basename(cmd.text)
    if INTERPRETERS.match(name):
        return ASK, f"{name} runs arbitrary code"
    if name in WRAPPERS and any(INTERPRETERS.match(os.path.basename(w.text)) for w in words[1:]):
        return ASK, f"{name} runs an interpreter"
    if "/" in cmd.text:
        return FALL, "command by path"
    checker = CHECKERS.get(name)
    if checker is None:
        return FALL, f"unknown command {name}"

    args = [w.text for w in words[1:]]
    if any(w.dynamic for w in words[1:]):
        return FALL, "variable expansion in arguments"

    recursive = name in RECURSIVE and (name != "grep" or short_flag(args, "rR") or long_flag(args, "--recursive"))
    skip = False
    for a in args:
        if skip:
            skip = False
            continue
        key, _, val = a.partition("=")
        if key in SECRET_CHECK_SKIP_VALUE:
            skip = not val
            continue
        if secret_path(a, ctx["cwd"], recursive) or (val and a.startswith("-") and secret_path(val, ctx["cwd"], recursive)):
            return ASK, "reads secret path"

    return checker(args, ctx)


RAW_INTERPRETER = re.compile(
    r"(^|[\s;&|(`/]|\$\()(python[\d.]*|bash|sh|zsh|node|perl|ruby|eval|osascript|npx|uvx)(\s|$)"
    r"|\buv\s+run\b|-exec\b|\bsystem\s*\("
)
RAW_SECRET = re.compile(
    r"/\.(aws|kube|ssh|gnupg|tsh|netrc|npmrc)\b|/\.config/(secrets|gh/hosts)|/\.docker/config\.json"
    r"|(^|[\s/\"'])\.env\b|credentials|/[^/\s\"']*(token|secret)[^/\s\"']*|\bprintenv\b|find-\w+-password"
)


def decide(command, cwd):
    ctx = {"cwd": cwd}
    try:
        segs = segments(tokenize(command))
    except Unparseable as e:
        if RAW_INTERPRETER.search(command):
            return ASK, f"unparseable ({e}) and runs arbitrary code"
        if RAW_SECRET.search(command):
            return ASK, f"unparseable ({e}) and touches secrets"
        return FALL, f"unparseable: {e}"
    if not segs:
        return FALL, "empty"
    worst = (ALLOW, "")
    for words, redirs in segs:
        decision, reason = check_segment(words, redirs, ctx)
        if decision == ASK:
            return decision, reason
        if decision == FALL and worst[0] == ALLOW:
            worst = (decision, reason)
    return worst


def log(entry):
    try:
        os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > LOG_MAX_BYTES:
            os.replace(LOG_PATH, LOG_PATH + ".1")
        fd = os.open(LOG_PATH, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def main():
    try:
        payload = json.load(sys.stdin)
        command = payload.get("tool_input", {}).get("command", "")
        cwd = payload.get("cwd") or os.getcwd()
        decision, reason = decide(command, cwd)
    except Exception as e:  # never break Bash because the hook crashed
        log({"ts": time.time(), "decision": "error", "reason": repr(e)})
        return
    if decision != ALLOW:
        log({"ts": time.time(), "cwd": cwd, "command": command, "decision": decision, "reason": reason})
    if decision == FALL:
        return
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": f"bash-readonly: {reason or 'read-only command'}",
    }}))


if __name__ == "__main__":
    main()
