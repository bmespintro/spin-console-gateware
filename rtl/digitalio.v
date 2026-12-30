`timescale 1ns / 1ps
// digitalio.v - digital output synthesiser
//
// This module receives a FIFO with states and deadlines
// and returns the generated 16-bit state.
//
// The 64-bit input wire should consist of {deadline[47:0], state[15:0]}
module digitalio (
  input  wire        clk,
  input  wire        rst,
  input  wire        stop,
  input  wire [47:0] t_now,
  input  wire [15:0] state_idle,

  input  wire [63:0] rx,           // 48 deadline bits, 16 state bits
  input  wire        rx_valid,     // FIFO is ready to pull
  output wire        rx_ready,     // ready to receive

  output wire [15:0] out,
  output wire        late
);

  // decoder state
  reg         busy;  // whether we have a deadline queued up
  reg         idle;  // whether the idle state should play

  wire [47:0] rx_deadline = rx[63:16];
  wire [15:0] rx_state = rx[15:0];

  // local output state and deadline registers
  reg  [15:0] state_queue;
  reg  [15:0] state_out;
  reg  [47:0] deadline;

  // We're due to output the signal when the deadline is up and we actually
  // have something in the barrel.
  wire        due = busy && (t_now >= deadline);

  // Ready to receive if we don't have a deadline queued up,
  // or if we're currently playing the output (the deadline and state are
  // buffered, so we can output and read at the same time).
  assign rx_ready = (!busy) || due;

  // If everyone is ready, indicate that we want to accept a new value
  wire accept = rx_valid && rx_ready;

  // If we're due but the time is not exact, raise the late flag
  assign late = due && (t_now != deadline);

  // Allows a new change to come in right as one is played,
  // in which case we stay busy. If we are due without a new deadline,
  // we're no longer busy.
  always @(posedge clk) begin
    if (rst || stop) busy <= 1'b0;
    else if (accept) busy <= 1'b1;
    else if (due) busy <= 1'b0;
  end

  always @(posedge clk) begin
    if (rst || stop) begin
      idle <= 1'b1;
    end else begin
      // If an output is due, play it.
      if (due) begin
        idle      <= 1'b0;
        state_out <= state_queue;
      end

      // If we are ready to accept a new state, store it
      if (accept) begin
        state_queue <= rx_state;
        deadline    <= rx_deadline;
      end
    end
  end

  // Output either the idle state or the latched output state
  assign out = idle ? state_idle : state_out;

endmodule
