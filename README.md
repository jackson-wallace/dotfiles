# dotfiles

Nix flake: [home-manager](https://github.com/nix-community/home-manager) homes for macOS, plus a NixOS host (`xps`) running sway.

| Machine      | Flake target                  | OS                         |
| ------------ | ----------------------------- | -------------------------- |
| Work MacBook | `jwallace@Jwallace-Macbook16` | macOS (aarch64), work host |
| Personal Mac | `jacks@mac`                   | macOS (aarch64)            |
| Dell XPS     | `xps`                         | NixOS                      |

The repo must live at `~/repos/dotfiles`. The path is hardcoded in `modules/home-manager.nix`.

## Layout

The flake uses the [dendritic pattern](https://github.com/mightyiam/dendritic). Every file in `modules/` is a [flake-parts](https://flake.parts) module, auto-imported by [import-tree](https://github.com/vic/import-tree) (paths starting with `_` are skipped). Each file holds one feature, both its NixOS and home-manager sides, and writes into named modules:

| Module                                               | Used by                        |
| ---------------------------------------------------- | ------------------------------ |
| `homeManager.base`                                   | every home                     |
| `homeManager.darwin`                                 | both Macs                      |
| `homeManager.work`                                   | work MacBook                   |
| `homeManager.desktop`, `nixos.base`, `nixos.desktop` | xps                            |
| `homeManager.claude-auto`                            | xps (enables Claude auto mode) |

Hosts in `modules/hosts/` pick which of these to import. To add a feature, add a file. To change what a host gets, edit its host file.

## Macs

home-manager picks the flake target from `$USER@$(hostname)`, so no `#target` is needed. The work MacBook also imports `work` (`modules/work.nix`), which skips the nix-managed Claude install (settings still merge into dx's `settings.json`).

1. Install [Nix](https://nixos.org/download/).
2. Clone and apply. Existing files are backed up with an `.hm-bak` suffix.

   ```sh
   git clone https://github.com/jackson-wallace/dotfiles.git ~/repos/dotfiles
   NIX_CONFIG='experimental-features = nix-command flakes' \
     nix run home-manager -- switch --flake ~/repos/dotfiles -b hm-bak
   ```

Update:

```sh
nix flake update --flake ~/repos/dotfiles
home-manager switch --flake ~/repos/dotfiles -b hm-bak
```

On both Macs, casks and work tools still come from Homebrew. The exception is Firefox on `mac`: home-manager installs its cask if it's missing, and Firefox updates itself after that. You only need `NIX_CONFIG` on the first run. After that, `nix.settings` in `modules/nix.nix` keeps flakes enabled through `~/.config/nix/nix.conf`.

## Dell XPS (NixOS)

Host-specific config lives in `modules/hosts/xps/`. Home-manager runs as a NixOS module (user `jackson`, importing `base`, `desktop`, `firefox` and `claude-auto`).

1. Use the graphical installer: wipe the disk, enable LUKS encryption, and set user `jackson` and hostname `xps` (nixos-rebuild uses the hostname as the flake target).
2. Boot, then clone:

   ```sh
   nix-shell -p git --run 'git clone https://github.com/jackson-wallace/dotfiles.git ~/repos/dotfiles'
   ```

3. Replace the placeholder hardware config. If `/etc/nixos/configuration.nix` has any `boot.initrd.luks` lines, copy them into `modules/hosts/xps/default.nix`. Also set `system.stateVersion` there to the installer's release.

   ```sh
   cp /etc/nixos/hardware-configuration.nix ~/repos/dotfiles/modules/hosts/xps/_hardware-configuration.nix
   ```

4. Check the model. If it isn't `7390`, change `nixos-hardware.nixosModules.dell-xps-13-7390` in `modules/hosts/xps/default.nix` to match.

   ```sh
   sudo dmidecode -s system-product-name
   ```

5. Apply, then commit the hardware config:

   ```sh
   sudo nixos-rebuild switch --flake ~/repos/dotfiles
   ```

Update:

```sh
nix flake update --flake ~/repos/dotfiles
sudo nixos-rebuild switch --flake ~/repos/dotfiles
```

Kanata runs as root and reads `config/kanata/kanata.kbd` from the store, so changes to it need a rebuild.

## Editing

Files in `config/` are symlinked into `~/.config`, so edits apply without a switch. Changes to `modules/*.nix`, including zsh, need a switch (or a rebuild on the xps).
