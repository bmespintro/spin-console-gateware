`timescale 1ns / 1ps
// DNA_PORT.v - simulation model of the Xilinx primitive, for Icarus Verilog and Verilator.
// Vivado brings its own, so this file is not part of the Vivado project.
module DNA_PORT #(
  parameter [56:0] SIM_DNA_VALUE = 57'h0
)(
  output wire DOUT,
  input  wire CLK,
  input  wire DIN,
  input  wire READ,
  input  wire SHIFT
);
  reg [56:0] value;
  initial value = 57'd0;

  always @(posedge CLK) begin
    if (READ)       value <= SIM_DNA_VALUE;
    else if (SHIFT) value <= {value[55:0], DIN};
  end

  assign DOUT = value[56];
endmodule
