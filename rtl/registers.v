`timescale 1ns / 1ps
// registers.v - all registers that the CPU can access.
//
// docs/registers.md describes them. Change it together with this file: "make lint" checks
// that the names, addresses and access types match.
//
// Two rules for the housekeeping block, which has the same offsets as Red Pitaya's stock
// image, v0.94: ID and VERSION must keep their offsets forever (from v1, at least),
// because they tell the driver whether it understands the rest.
// And do not use the offsets of other v0.94 registers for anything else.
//
// Addresses without a register read 0 and ignore writes, and so do writes of less than a
// full 32-bit word.
module registers #(
  parameter integer GATEWARE_VERSION = 0,
  parameter integer RELEASE = 0
)(
  input  wire        clk,
  input  wire        rst,            // synchronous, active high

  // register bus from axil_bridge: rd_data has to follow one cycle after rd_en
  input  wire        wr_en,
  input  wire [18:0] wr_addr,
  input  wire [31:0] wr_data,
  input  wire [3:0]  wr_strb,
  input  wire        rd_en,
  input  wire [18:0] rd_addr,
  output reg  [31:0] rd_data,

  // housekeeping
  input  wire [56:0] dna,
  input  wire [3:0]  led_status,     // LEDs 7:4, controlled by FPGA logic
  output reg  [3:0]  led_user,       // LEDs 3:0, controlled by the CPU

  // sequencer
  input  wire [47:0] t_now,
  input  wire [15:0] out_state,
  output reg  [15:0] idle_dig
);
  // relative to 0x4000_0000
  localparam [18:0] HOUSEKEEPING = 19'h0_0000,
                    SEQUENCER    = 19'h1_0000;

  localparam [18:0] ID        = HOUSEKEEPING + 19'h000,
                    DNA_LO    = HOUSEKEEPING + 19'h004,
                    DNA_HI    = HOUSEKEEPING + 19'h008,
                    LED       = HOUSEKEEPING + 19'h030,
                    VERSION   = HOUSEKEEPING + 19'h06C,
                    T_NOW_LO  = SEQUENCER    + 19'h020,
                    T_NOW_HI  = SEQUENCER    + 19'h024,
                    IDLE_DIG  = SEQUENCER    + 19'h048,
                    OUT_STATE = SEQUENCER    + 19'h054;

  localparam [31:0] ID_VALUE = {24'h53_5043, 7'd0, RELEASE != 0};

  // No register uses the upper half of the written word yet. Verilator would warn about
  // that, and it stays quiet for signals named "unused". Remove this with the first
  // register that needs all 32 bits.
  wire unused = &{1'b0, wr_data[31:16]};

  // ---------------- writes ----------------
  always @(posedge clk) begin
    if (rst) begin                                 // reset output wires
      led_user <= 4'd0;
      idle_dig <= 16'd0;
    end else if (wr_en && wr_strb == 4'hF) begin   // process incoming write operations
      case (wr_addr)
        LED:      led_user <= wr_data[3:0];        // put the 4 low bits of the input data into led_user
        IDLE_DIG: idle_dig <= wr_data[15:0];       // put the lower 16 bits of the input into idle_dig
        default: ;                                 // sinkhole all other writes
      endcase
    end
  end

  // ---------------- reads ----------------
  // The CPU needs two reads for the 48-bit time, and the clock moves on in between.
  // So reading the lower half also keeps a copy of the upper half from the same cycle.
  reg [15:0] t_now_hi;

  always @(posedge clk) begin
    if (rst) begin
      rd_data  <= 32'd0;
      t_now_hi <= 16'd0;
    end else if (rd_en) begin
      case (rd_addr)
        ID:        rd_data <= ID_VALUE;                       // output the ID
        DNA_LO:    rd_data <= dna[31:0];                      // output the low bits of the DNA
        DNA_HI:    rd_data <= {7'd0, dna[56:32]};             // output the high bits of the DNA, pad with 0
        LED:       rd_data <= {24'd0, led_status, led_user};  // output the concatenated LED states, pad with 0
        VERSION:   rd_data <= GATEWARE_VERSION;               // output version
        T_NOW_LO: begin
          rd_data  <= t_now[31:0];                            // output the low bits of the timer
          t_now_hi <= t_now[47:32];                           // store the high bits for subsequent readout
        end
        T_NOW_HI:  rd_data <= {16'd0, t_now_hi};              // output the stored high bits of the timer, pad with 0
        IDLE_DIG:  rd_data <= {16'd0, idle_dig};              // output idle digital state
        OUT_STATE: rd_data <= {16'd0, out_state};             // output out state
        default:   rd_data <= 32'd0;                          // return zero for invalid reads
      endcase
    end
  end
endmodule
