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
        yosys
        (python3.withPackages (ps: [
          # The nixpkgs package builds cocotb without its version number, and then fails a check.
          # Can go back to ps.cocotb once that is fixed there.
          (ps.cocotb.overridePythonAttrs (old: {
            nativeBuildInputs = old.nativeBuildInputs ++ [ps.pyprojectVersionPatchHook];
            # The ipython test fails at build time, but we don't need that now
            disabledTests = old.disabledTests ++ ["test_ipython_support_interactive"];
          }))
          ps.pytest

          # Docs
          ps.sphinx
          ps.myst-parser
          ps.furo
        ]))
      ];
    };
  };
}
