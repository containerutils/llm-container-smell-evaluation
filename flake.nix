{
  description = "Do LLMs Reproduce Dockerfile Smells? - Research Environment";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      supportedSystems = [ "aarch64-darwin" "x86_64-darwin" "x86_64-linux" "aarch64-linux" ];
      forEachSystem = f: nixpkgs.lib.genAttrs supportedSystems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      devShells = forEachSystem (pkgs: {
        default = pkgs.mkShell {
          packages = with pkgs; [
            just
            opentofu
            awscli2
            python3
            uv
            hadolint
            grype
            trivy
            grpcurl
            jq
            yq-go
            git
            cosign
            texliveFull
          ];

          shellHook = ''
            echo "[PROGRESS] reproducible Nix development environment loaded"
            echo "Available commands: just doctor, just test"
          '';
        };
      });
    };
}
