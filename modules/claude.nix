{
  flake.modules.homeManager.base =
    {
      config,
      lib,
      pkgs,
      link,
      ...
    }:
    {
      # a module option rather than a slot of its own so base can default to safe; hosts opt in by importing claude-auto
      options.claude.autoMode = lib.mkEnableOption "Claude Code auto permission mode";

      config = lib.mkMerge [
        {
          home.file.".claude/CLAUDE.md".source = link "config/claude/CLAUDE.md";
          nixpkgs.config.allowUnfreePredicate = pkg: lib.getName pkg == "claude-code";
        }

        {
          programs.claude-code.settings =
            if config.claude.autoMode then
              {
                permissions.defaultMode = "auto";
                # the readonly hook and ask rules would still prompt in auto mode; empty lists rather than omission
                # because mutableSettings merges into the existing settings.json and would keep the old values
                hooks.PreToolUse = lib.mkForce [ ];
                permissions.ask = lib.mkForce [ ];
              }
            else
              {
                disableAutoMode = "disable";
                permissions.defaultMode = "acceptEdits";
              };
        }

        {
          programs.claude-code = {
            enable = true;
            mutableSettings = true;
            settings = {
              editorMode = "vim";
              tui = "default"; # classic renderer so tmux copy-mode can scroll the session
              statusLine = {
                type = "command";
                command = toString (
                  pkgs.writeShellScript "claude-statusline" ''
                    input=$(cat)
                    dir=$(echo "$input" | ${lib.getExe pkgs.jq} -r '.workspace.current_dir // .cwd')
                    branch=$(${lib.getExe pkgs.git} -C "$dir" branch --show-current 2>/dev/null)
                    echo "$input" | ${lib.getExe pkgs.jq} -r --arg b "$branch" '"\(if $b != "" then "\($b) | " else "" end)\(.model.display_name) | \(.context_window.used_percentage // 0 | floor)%"'
                  ''
                );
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
                          flakeIgnore = [
                            "E501"
                            "W503"
                            "W504"
                            "E731"
                          ];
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
      ];
    };

  flake.modules.homeManager.claude-auto.claude.autoMode = true;
}
