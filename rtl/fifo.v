`timescale 1ns / 1ps
// fifo.v - A simple FIFO implementation

module fifo #(
  parameter WIDTH = 64,  // FIFO width in bits
  parameter ADDR_BITS = 4,  // the depth is (1 << ADDR_BITS) 
  // Memory type: "block", "distributed" (LUTs), or "auto" to let the tools decide. Only an
  // attribute uses this, so the linter would call it unused.
  /* verilator lint_off UNUSEDPARAM */
  parameter RAM_STYLE = "auto"
  /* verilator lint_on UNUSEDPARAM */
) (
  // timing and reset
  input  wire               clk,
  input  wire               rst,

  // RX (upstream)
  input  wire [(WIDTH-1):0] rx,       // input value
  input  wire               rx_valid, // input is ready to pull
  output wire               rx_ready, // FIFO is ready to receive

  // TX (downstream)
  input  wire               tx_ready,  // downstream is ready to receive
  output wire               tx_valid,  // the output is valid
  output wire [(WIDTH-1):0] tx,        // output

  // Level reporting
  output wire [ADDR_BITS:0] level
);

  localparam integer DEPTH = 1 << ADDR_BITS;

  // Declare the registers with the selected backing
  (* ram_style = RAM_STYLE *) reg [WIDTH-1:0] mem[0:DEPTH-1];

  // One bit more than the address
  reg [ADDR_BITS:0] rx_ptr, tx_ptr;

  // Connect the outputs 
  assign tx       = mem[tx_ptr[(ADDR_BITS-1):0]];  // transmit
  assign level    = rx_ptr - tx_ptr;  // fill level
  assign rx_ready = !level[ADDR_BITS];  // whether there is space in the FIFO
  assign tx_valid = level != 0;

  always @(posedge clk) begin
    if (rst) begin
      rx_ptr <= 0;
      tx_ptr <= 0;
    end else begin
      if (rx_ready && rx_valid) begin
        mem[rx_ptr[(ADDR_BITS-1):0]] <= rx;
        rx_ptr <= rx_ptr + 1'b1;
      end

      if (tx_ready && tx_valid) begin
        tx_ptr <= tx_ptr + 1'b1;
      end
    end
  end

endmodule
