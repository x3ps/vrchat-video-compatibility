{
  description = "VRChat world development tools";
  inputs.nixpkgs.url = "nixpkgs";

  outputs = { nixpkgs, ... }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
      lorebook = pkgs.stdenvNoCC.mkDerivation rec {
        pname = "lorebook";
        version = "0.1.2";
        src = pkgs.fetchurl {
          url = "https://github.com/bobuk/lorebook/releases/download/v${version}/lb-v${version}-x86_64-unknown-linux-gnu.tar.gz";
          hash = "sha256-RRWYasht/UYdSvZC1YzAJgy7O7+xThZPDPKI8XaC1P8=";
        };
        nativeBuildInputs = [ pkgs.autoPatchelfHook ];
        buildInputs = [ pkgs.stdenv.cc.cc.lib ];
        installPhase = ''install -Dm755 lb "$out/bin/lb"'';
      };
      unityMcp = pkgs.writeShellScriptBin "unity-mcp-server" ''
        exec ${pkgs.uv}/bin/uvx --python ${pkgs.python312}/bin/python3 \
          --from mcpforunityserver==10.3.0 --with mcp==1.30.0 --with fastmcp==3.4.13 \
          mcp-for-unity --transport http --http-url http://127.0.0.1:8080 "$@"
      '';
    in {
      devShells.${system}.default = pkgs.mkShellNoCC {
        packages = [
          lorebook unityMcp pkgs.python312 pkgs.ffmpeg-full pkgs.hugo pkgs.actionlint
          (pkgs.writeShellScriptBin "videolab-serve" ''
            set -eu
            cd generated/matrix/media
            exec ${pkgs.caddy}/bin/caddy file-server --listen 127.0.0.1:8765 --root .
          '')
        ];
        VIDEOLAB_FONT = "${pkgs.dejavu_fonts}/share/fonts/truetype/DejaVuSans.ttf";
      };
    };
}
