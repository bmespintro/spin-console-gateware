`timescale 1ns / 1ps
// digital_channel.v - full digital synth pipeline,
// including a FIFO and the digital decoder stage

module digital_channel #(
  parameter integer ADDR_BITS = 4  // the FIFO holds 2^ADDR_BITS changes
) (
  input  wire        clk,
  input  wire        rst,
  input  wire        stop,               // drop all changes and go back to idle
  input  wire [47:0] t_now,
  input  wire [15:0] idle,

  input  wire [63:0] rx,                 // 48 deadline bits, 16 state bits
  input  wire        rx_valid,
  output wire        rx_ready,
  output wire [9:0]  level,              // number of waiting changes

  output wire [15:0] out,
  output wire        late
);
  // wires from the FIFO to the synthesiser
  wire [63:0] next;
  wire next_valid, next_ready;
  wire [ADDR_BITS:0] fifo_level;

  // FIFO instance, fixed 64-bit width, parametric depth
  fifo #(
    .WIDTH    (64),
    .ADDR_BITS(ADDR_BITS),
    .RAM_STYLE("distributed")
  ) fifo (
    .clk     (clk),
    .rst     (rst || stop),
    .rx      (rx),
    .rx_valid(rx_valid),
    .rx_ready(rx_ready),
    .tx_ready(next_ready),
    .tx_valid(next_valid),
    .tx      (next),
    .level   (fifo_level)
  );

  // Digital synth
  digitalio synth (
    .clk       (clk),
    .rst       (rst),
    .stop      (stop),
    .t_now     (t_now),
    .state_idle(idle),
    .rx        (next),
    .rx_valid  (next_valid),
    .rx_ready  (next_ready),
    .out       (out),
    .late      (late)
  );


  // the synthesiser holds one more change while it is not ready
  assign level = {{(9 - ADDR_BITS) {1'b0}}, fifo_level} + {9'd0, !next_ready};
endmodule
