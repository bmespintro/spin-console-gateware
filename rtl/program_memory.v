`timescale 1ns / 1ps
// program_memory.v - wraps the program memory block
//
// The program memory is currently 128 bits wide,
// 2048 elements deep and resides in block RAM.
// This fits on the Z7010. The depth is currently not parameteric,
// but 2048 instructions and loop instructions should cover any use case.
//
// This module handles CPU read and write operations,
// locks writes while the decoder is running 
// and allows the decoder to request instructions

module program_memory (
  input  wire         clk,

  // AXI comms
  input  wire         wr_en,
  input  wire [18:0]  wr_addr,
  input  wire [31:0]  wr_data,
  input  wire [3:0]   wr_strb,
  input  wire [18:0]  rd_addr,       // stays the same until the next read
  output wire [31:0]  rd_data,       // 0 if the address is somewhere else

  // decoder access
  input  wire         running,       // whether the decoder is running
  input  wire [10:0]  pc,            // number of the instruction
  output reg  [127:0] instruction    // one cycle after pc
);

  // ---------------- Setup ----------------

  // 2048*128-bit memory block.
  (* ram_style = "block" *) reg [127:0] mem[0:2047];

  // where it maps onto the AXI bus
  localparam [18:0] PMEM_ADDR = 19'h2_0000;

  // Readout index in elements, ensures that only one
  // client can set the read address at any given time.
  wire [10:0] rd_index = running ? pc : rd_addr[14:4];

  // ---------------- Decoder instruction access ----------------

  always @(posedge clk) begin
    instruction <= mem[rd_index];
  end

  // ---------------- R/W from CPU ----------------

  // writes
  // Performs a write into the given address if all conditions are met:
  //  - CPU want to write
  //  - address is valid
  //  - the address is on a word boundary (divisible by 4)
  //  - the write is a full word (0b'1111 strobe, all 4 bytes)
  //  - the decoder is not locking the memory
  wire wr_addr_valid = (wr_addr[18:15] == PMEM_ADDR[18:15]) && (wr_addr[1:0] == 2'b00);
  wire wr_allowed = wr_en && (wr_strb == 4'hF) && (!running) && wr_addr_valid;

  // Only one of the four words of the instruction is written, the others stay.
  integer i;
  always @(posedge clk) begin
    for (i = 0; i < 4; i = i + 1) begin
      if (wr_allowed && wr_addr[3:2] == i[1:0]) mem[wr_addr[14:4]][32*i+:32] <= wr_data;
    end
  end

  // reads
  // Emits the word at the address, provided that the address is valid and the
  // decoder is not locking the memory. Gives 0 otherwise.
  wire rd_allowed = (!running) && (rd_addr[18:15] == PMEM_ADDR[18:15]) && (rd_addr[1:0] == 2'b00);
  assign rd_data = rd_allowed ? instruction[32*rd_addr[3:2]+:32] : 32'b0;

endmodule
