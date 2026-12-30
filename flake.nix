{
  description = "spin-console-gateware sim environemtn (Vivado not included)";

  inputs.nixpkgs.url = "github:nixos/nixpkgs/nixos-unstable";

  outputs = {
    self,
    nixpkgs,
  }: let
    pkgs = nixpkgs.legacyPackages.x86_64-linux;
  in {
    devShells.x86_64-linux.default = pkgs.mkShell {
      packages = with pkgs; [
        iverilog
        verilator
        (python3.withPackages (ps: [ps.cocotb ps.pytest]))
      ];
    };
  };
}
