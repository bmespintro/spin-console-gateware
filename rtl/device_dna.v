`timescale 1ns / 1ps
// device_dna.v - reads the FPGA's device DNA, a 57-bit number that identifies the chip.
//
// AMD burns the number into fuses in the factory. It is usually unique, but up to 32 chips
// of a family can share one (UG470). The CPU cannot read the fuses by itself, and our
// logic can only get at them through a shift register, the DNA_PORT primitive: a clock
// edge with READ high loads the number and shows the first bit, and every clock edge with
// SHIFT high shows the next one. The first bit is bit 56, as in Red Pitaya's stock image,
// so both report the same number.
//
// DNA_PORT accepts at most 100 MHz. Here its clock is our clock divided by 16, made by a
// register. Vivado does not check the timing of a clock like that, and it does not need
// to: the inputs change 9 cycles (72 ns) before the rising edge, and the output is sampled
// 7 cycles (56 ns) after it.
module device_dna #(
  parameter [56:0] SIM_DNA = 57'h123_4567_89AB_CDEF   // only used in simulations
)(
  input  wire        clk,
  input  wire        rst,        // synchronous, active high
  output wire [56:0] dna         // 0 until it is complete, 7.3 us after the reset
);
  reg  [3:0]  phase;             // position within one slow clock period
  reg  [5:0]  count;             // bits read so far
  reg  [56:0] bits;
  reg         slow_clk;
  wire        dout;

  wire done = count == 6'd57;

  always @(posedge clk) begin
    if (rst) begin
      phase    <= 4'd0;
      count    <= 6'd0;
      bits     <= 57'd0;
      slow_clk <= 1'b0;
    end else if (!done) begin
      phase    <= phase + 1'b1;
      slow_clk <= phase[3];      // low for 8 cycles, then high for 8 cycles
      if (phase == 4'd15) begin
        bits  <= {bits[55:0], dout};
        count <= count + 1'b1;
      end
    end
  end

  DNA_PORT #(.SIM_DNA_VALUE(SIM_DNA)) dna_port (
    .CLK(slow_clk),
    .READ(count == 6'd0),        // load the number in the first period,
    .SHIFT(count != 6'd0),       // move on by one bit in all others
    .DIN(1'b0),
    .DOUT(dout)
  );

  assign dna = done ? bits : 57'd0;
endmodule
