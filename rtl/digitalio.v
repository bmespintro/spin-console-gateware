`timescale 1ns / 1ps
// digitalio.v - digital output synthesiser
//
// This module receives a FIFO with states and deadlines (not implemented yet)
// and returns the generated 16-bit state.
module digitalio (
  input  wire        clk,
  input  wire        rst,
  input  wire        stop,
  input  wire [47:0] t_now,
  input  wire [15:0] state_idle,

  input  wire [15:0] state_in,     // State to output
  input  wire [47:0] deadline_in,  // deadline wire
  input  wire        tx_valid,     // FIFO is ready to pull
  output wire        rx_ready,     // ready to receive

  output wire [15:0] out
);

  // decoder state
  reg ready;
  reg idle;
  assign rx_ready = ready;

  // local output state and deadline registers
  reg [15:0] state_queue;
  reg [15:0] state_out;
  reg [47:0] deadline;

  wire accept = tx_valid && ready;
  wire due    = (!ready) && (t_now >= deadline);

  always @(posedge clk) begin
    if (rst || stop) begin
      ready <= 1'b1;
      idle  <= 1'b1;
    end else begin
      // If we are ready to receive and the sender is ready to send,
      // grab the state andc the deadline
      if (accept) begin
        state_queue <= state_in;
        deadline    <= deadline_in;
        ready       <= 1'b0;
      end

      // If not ready (meaning we already have something in the queue)
      // and the deadline is met, output the state
      if (due) begin
        idle      <= 1'b0;
        ready     <= 1'b1;
        state_out <= state_queue;
      end
    end
  end

  // Output either the idle state or the latched output state
  assign out = idle ? state_idle : state_out;

endmodule
