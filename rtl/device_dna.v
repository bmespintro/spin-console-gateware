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
  reg  [3:0]  phase;             // phase within the divided clock
  reg  [5:0]  count;             // number of bits read so far
  reg  [56:0] bits;              // collects bits and holds the finished string
  reg         slow_clk;          // divided clock source
  wire        dout;

  wire done = count == 6'd57;    // raise the done flag if the count reaches 57

  always @(posedge clk) begin
    if (rst) begin                     // zero out conters on reset
      phase    <= 4'd0;
      count    <= 6'd0;
      bits     <= 57'd0;
      slow_clk <= 1'b0;
    end else if (!done) begin          // if not reset and not done,
      phase    <= phase + 1'b1;        // increment phase on every fast clock cycle
      slow_clk <= phase[3];            // low for 8 cycles, then high for 8 cycles
      if (phase == 4'd15) begin        // when the phase is 15 (slow_clk is about to go low),
        bits  <= {bits[55:0], dout};   // shift bits register up and concatenate the new bit
        count <= count + 1'b1;         // increment counter
      end
    end
  end

  // attach to the DNA_PORT module
  DNA_PORT #(.SIM_DNA_VALUE(SIM_DNA)) dna_port (
    .CLK(slow_clk),              // feed it the slow clock
    .READ(count == 6'd0),        // load the number in the first period,
    .SHIFT(count != 6'd0),       // move on by one bit in all others
    .DIN(1'b0),                  // don't append anything to the shift register
    .DOUT(dout)                  // grab the output to then append to our own wire
  );

  // the output wire is switched to the completed readout
  // intermediate states are not emitted
  assign dna = done ? bits : 57'd0;
endmodule
