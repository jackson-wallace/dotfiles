{
  lib,
  pkgs,
  isWork,
  claudeAutoMode,
  link,
  ...
}:
lib.mkMerge [
  {
    home.file.".claude/CLAUDE.md".source = link "config/claude/CLAUDE.md";
  }

  # on work hosts dx owns the claude install; settings merge into its settings.json
  (lib.mkIf (!isWork) {
    nixpkgs.config.allowUnfreePredicate = pkg: lib.getName pkg == "claude-code";
  })

  # claudeAutoMode is a per-host flag set in flake.nix; off everywhere unless a host opts in
  {
    programs.claude-code.settings =
      if claudeAutoMode then
        { permissions.defaultMode = "auto"; }
      else
        {
          disableAutoMode = "disable";
          permissions.defaultMode = "acceptEdits";
        };
  }

  {
    programs.claude-code = {
      enable = true;
      package = lib.mkIf isWork null;
      mutableSettings = true;
      settings = {
        editorMode = "vim";
        tui = "default"; # classic renderer so tmux copy-mode can scroll the session
        statusLine = {
          type = "command";
          command = toString (pkgs.writeShellScript "claude-statusline" ''
            input=$(cat)
            dir=$(echo "$input" | ${lib.getExe pkgs.jq} -r '.workspace.current_dir // .cwd')
            branch=$(${lib.getExe pkgs.git} -C "$dir" branch --show-current 2>/dev/null)
            echo "$input" | ${lib.getExe pkgs.jq} -r --arg b "$branch" '"\(if $b != "" then "\($b) | " else "" end)\(.model.display_name) | \(.context_window.used_percentage // 0 | floor)%"'
          '');
        };
        effortLevel = "medium";
        attribution.commit = "";
        attribution.pr = "🤖 Generated with [Claude Code](https://claude.com/claude-code)";
        enabledPlugins = {
          "mattpocock-skills@claude-plugins-official" = true;
        };
        autoMemoryEnabled = false;
        spinnerTipsEnabled = false;
        disableBundledSkills = true;
        disableWorkflows = true;
        disableRemoteControl = true;
        disableClaudeAiConnectors = true;
        disableArtifact = true;
        # read-only Bash is approved by the hook; prefix rules can't tell `git branch` from `git branch -D`
        hooks.PreToolUse = [
          {
            matcher = "Bash";
            hooks = [
              {
                type = "command";
                command = toString (
                  pkgs.writers.writePython3 "claude-bash-readonly" {
                    flakeIgnore = [ "E501" "W503" "W504" "E731" ];
                  } (builtins.readFile ../config/claude/hooks/bash_readonly.py)
                );
              }
            ];
          }
        ];
        permissions.allow = [
          "Bash(npm test:*)"
          "Bash(npm run lint:*)"
          "Bash(tsc:*)"
          "WebFetch"
          "WebSearch"
        ];
        # backstop if the hook is missing; settings ask rules also override a hook allow
        permissions.ask = [
          "Bash(git push:*)"
          "Bash(git reset --hard:*)"
          "Bash(rm:*)"
          "Bash(git add:*)"
          "Bash(git commit:*)"
          "Bash(git clean:*)"
          "Bash(git branch -D:*)"
          "Bash(git checkout .:*)"
          "Bash(git restore .:*)"
          "Bash(git stash drop:*)"
        ];
        permissions.deny = [
          "EnterPlanMode"
          "ExitPlanMode"
          "DesignSync"
          "NotebookEdit"
          "SendMessage"
          "PushNotification"
          "RemoteTrigger"
          "ReportFindings"
          "ScheduleWakeup"
          "AskUserQuestion"
          "CronCreate"
          "CronDelete"
          "CronList"
        ];
      };
    };
  }
]
