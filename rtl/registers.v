`timescale 1ns / 1ps
// registers.v - control and status registers.
//
// Offsets, names and meanings come from the register table in the sequencer spec. Only
// the ones below exist so far.
//
// Offset  Name       Access  Meaning
// 0x000   ID         R       0x5053_0002, tells our gateware from other bitstreams
// 0x020   T_NOW_LO   R       clock cycles since reset, bits 31:0; also latches T_NOW_HI
// 0x024   T_NOW_HI   R       bits 47:32, from the moment T_NOW_LO was last read
// 0x048   IDLE_DIG   R/W     digital idle state, bits 15:0
// 0x054   OUT_STATE  R       current digital state, bits 15:0
// 0x06C   VERSION    R       31:24 major, 23:16 minor, 15:8 patch, bit 0 development build
//
// ID and VERSION must keep their offsets forever: they tell the driver whether it
// understands the rest. Other addresses read 0 and ignore writes, and so do writes of
// less than a full 32-bit word.
module registers #(
  parameter integer GATEWARE_VERSION = 0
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

  input  wire [47:0] t_now,
  input  wire [15:0] out_state,
  output reg  [15:0] idle_dig
);
  localparam [18:0] ID        = 19'h000,
                    T_NOW_LO  = 19'h020,
                    T_NOW_HI  = 19'h024,
                    IDLE_DIG  = 19'h048,
                    OUT_STATE = 19'h054,
                    VERSION   = 19'h06C;

  localparam [31:0] ID_VALUE = 32'h5053_0002;

  // No register uses the upper half of the written word yet. Verilator would warn about
  // that, and it stays quiet for signals named "unused". Remove this with the first
  // register that needs all 32 bits.
  wire unused = &{1'b0, wr_data[31:16]};

  // ---------------- writes ----------------
  always @(posedge clk) begin
    if (rst) begin
      idle_dig <= 16'd0;
    end else if (wr_en && wr_strb == 4'hF) begin
      case (wr_addr)
        IDLE_DIG: idle_dig <= wr_data[15:0];
        default: ;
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
        ID:        rd_data <= ID_VALUE;
        T_NOW_LO: begin
          rd_data  <= t_now[31:0];
          t_now_hi <= t_now[47:32];
        end
        T_NOW_HI:  rd_data <= {16'd0, t_now_hi};
        IDLE_DIG:  rd_data <= {16'd0, idle_dig};
        OUT_STATE: rd_data <= {16'd0, out_state};
        VERSION:   rd_data <= GATEWARE_VERSION;
        default:   rd_data <= 32'd0;
      endcase
    end
  end
endmodule
