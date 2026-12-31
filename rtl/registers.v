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
) (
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
  input  wire [15:0] dig_state,
  output reg  [15:0] dig_idle,

  // digital
  input  wire        dig_ready,
  input  wire        dig_late,
  input  wire [9:0]  dig_level,
  output reg  [47:0] dig_deadline,
  output reg  [15:0] dig_set,
  output reg         dig_stop,
  output reg         dig_commit

);
  // relative to 0x4000_0000
  localparam [18:0] HOUSEKEEPING = 19'h0_0000, SEQUENCER = 19'h1_0000, INJECTION = 19'h1_1000;

  localparam [18:0] ID         = HOUSEKEEPING + 19'h000,
                    DNA_LO     = HOUSEKEEPING + 19'h004,
                    DNA_HI     = HOUSEKEEPING + 19'h008,
                    LED        = HOUSEKEEPING + 19'h030,
                    VERSION    = HOUSEKEEPING + 19'h06C,
					ERRORS     = SEQUENCER    + 19'h010,
					CLR_ERR    = SEQUENCER    + 19'h014,
                    T_NOW_LO   = SEQUENCER    + 19'h020,
                    T_NOW_HI   = SEQUENCER    + 19'h024,
                    IDLE_DIG   = SEQUENCER    + 19'h048,
                    OUT_STATE  = SEQUENCER    + 19'h054,
				    CTRL       = INJECTION    + 19'h000,
					DIG_READY  = INJECTION    + 19'h004,
					DIG_FIFO   = INJECTION    + 19'h008,
					DIG_T_LO   = INJECTION    + 19'h00C,
					DIG_T_HI   = INJECTION    + 19'h010,
					DIG_STATE  = INJECTION    + 19'h014,
					DIG_COMMIT = INJECTION    + 19'h018;


  localparam [31:0] ID_VALUE = {24'h53_5043, 7'd0, RELEASE != 0};

  // The FIFO level comes out of a long calculation, so it gets a register of its own.
  // The CPU is far too slow to notice that the value is one cycle old.
  reg [9:0] dig_level_q;
  always @(posedge clk) dig_level_q <= dig_level;

  // A write is refused if we commit but the FIFO can't take it
  wire refused = dig_commit && (!dig_ready);

  // Keep track of error with a sticky register
  // If a reset comes in while an error is still active, it's not cleared
  reg [7:0] errors;
  reg clear_errors;
  always @(posedge clk) begin
    if (rst) errors <= 8'd0;
    else errors <= (clear_errors ? 8'd0 : errors) | {refused, 6'd0, dig_late};
  end

  // ---------------- writes ----------------
  always @(posedge clk) begin
    dig_commit   <= 1'b0;  // unless the case below says otherwise
    dig_stop     <= 1'b0;
    clear_errors <= 1'b0;
    if (rst) begin  // reset output wires
      led_user <= 4'd0;
      dig_idle <= 16'd0;
      dig_set <= 16'b0;
      dig_deadline <= 48'b0;
    end else if (wr_en && wr_strb == 4'hF) begin  // process incoming write operations
      case (wr_addr)
        LED:        led_user            <= wr_data[3:0];  // put the 4 low bits of the input data into led_user
        CLR_ERR:    clear_errors        <= wr_data[0];
        IDLE_DIG:   dig_idle            <= wr_data[15:0]; // put the lower 16 bits of the input into idle_dig
        CTRL:       dig_stop            <= wr_data[0];
        DIG_T_LO:   dig_deadline[31:0]  <= wr_data;
        DIG_T_HI:   dig_deadline[47:32] <= wr_data[15:0];
        DIG_STATE:  dig_set             <= wr_data[15:0];
        DIG_COMMIT: dig_commit          <= wr_data[0];
        default: ;                                        // sinkhole all other writes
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
        ID:         rd_data <= ID_VALUE;                       // output the ID
        DNA_LO:     rd_data <= dna[31:0];                      // output the low bits of the DNA
        DNA_HI:     rd_data <= {7'd0, dna[56:32]};             // output the high bits of the DNA, pad with 0
        LED:        rd_data <= {24'd0, led_status, led_user};  // output the concatenated LED states, pad with 0
        VERSION:    rd_data <= GATEWARE_VERSION;               // output version
        ERRORS:     rd_data <= {24'd0, errors};
        T_NOW_LO: begin
          rd_data  <= t_now[31:0];                             // output the low bits of the timer
          t_now_hi <= t_now[47:32];                            // store the high bits for subsequent readout
        end
        T_NOW_HI:   rd_data <= {16'd0, t_now_hi};              // output the stored high bits of the timer, pad with 0
        IDLE_DIG:   rd_data <= {16'd0, dig_idle};              // output idle digital state
        OUT_STATE:  rd_data <= {16'd0, dig_state};             // output out state
        DIG_T_LO:   rd_data <= dig_deadline[31:0];
        DIG_T_HI:   rd_data <= {16'd0, dig_deadline[47:32]};
        DIG_STATE:  rd_data <= {16'd0, dig_set};
        DIG_FIFO:   rd_data <= {22'd0, dig_level_q};
        DIG_READY:  rd_data <= {31'd0, dig_ready};
        default:    rd_data <= 32'd0;                          // return zero for invalid reads
      endcase
    end
  end
endmodule
