`timescale 1ns / 1ps
// decoder.v - decode compiled pulse sequences into digital and (soon to be
// implemented) analog outputs. Implements a custom instruction set with
// 128-bit instructions.
//
// Instruction format:
//  - bits 127:120: opcode (1 byte)
//  - bits 119:96:  arguments, depends on the opcode
//  - bits 95:64:   time delta in cycles (usually duration of pulse)
//
// Opcodes (WIP):
//  - 0x00 WAIT: do nothing
//  - 0x01 DIG: digital outputs
//    bits 119:96: reserved (idea: encode a*t + b with workspaces for time?)
//    bits 95:64: duration in clock cycles
//    bits 63:32: reserved (idea: encode a transformation with workspaces?)
//    bits 31:16: output mask (which outputs to change)
//    bits 15:0: output state
//  - 0xFE GOTO: jump to memory address unconditionally
//    bits 10:0: target location
//  - 0xFF END: stop execution

module decoder #(
  parameter [47:0] T_LEAD = 1024  // Put deadlines ~8 us in the future to prefill the FIFOs
) (
  // clock and reset
  input  wire         clk,
  input  wire         rst,
  input  wire [ 47:0] t_now,

  // external control
  input  wire         start,
  input  wire         stop,
  output reg          bad_opcode,

  // program memory connection
  output wire         running,
  output reg  [ 10:0] pc,
  input  wire [127:0] instr,

  // digital synth interface
  input  wire [ 15:0] dig_idle,
  output wire [ 63:0] dig_tx,
  input  wire         dig_tx_ready,
  output wire         dig_tx_valid

);

  // ---------------- constants ----------------

  // states
  localparam [2:0] ST_IDLE       = 3'h0,
				   ST_READ       = 3'h1,
				   ST_DECODE    = 3'h2,
				   ST_SEND_DIG  = 3'h3,
	               ST_SEND_END = 3'h4,
			       ST_FETCH    = 3'h5;
  // opcodes
  localparam [7:0] OP_WAIT = 8'h00, OP_DIG = 8'h01, OP_GOTO = 8'hFE, OP_END = 8'hFF;


  // ---------------- wiring ----------------

  // local state variables
  reg [  2:0] state;
  reg [ 15:0] dig_state;

  // cursor
  (* use_dsp = "yes" *)reg [ 47:0] cursor;

  // pipelined instructions, prefetched by pc
  reg [127:0] instr_q;
  always @(posedge clk) instr_q <= instr;
  // partially decoded instruction
  wire [7:0] opcode = instr_q[127:120];
  wire [47:0] delta = {16'b0, instr_q[95:64]};

  // combine the time jump into a single expression so it can be evaluated
  // outside the state machine and improve timing
  wire idle = state == ST_IDLE;
  wire [47:0] next_cursor = (idle ? t_now : cursor) + (idle ? T_LEAD : delta);

  // unused instruction bits
  wire unused = &{1'b0, instr[119:96], instr[63:32], instr_q[119:96], instr_q[63:32]};

  // running indicator towards program memory
  assign running      = state != ST_IDLE;

  // digital synth connections
  assign dig_tx       = {cursor, dig_state};  // always transmit the desired state
  assign dig_tx_valid = state == ST_SEND_DIG || state == ST_SEND_END;  // pull it valid in the 


  // ---------------- functions ----------------

  function [15:0] dig_new(input [15:0] old_state, input [15:0] mask, input [15:0] new_state);
    dig_new = (old_state & ~mask) | (new_state & mask);
  endfunction


  // main state machine loop
  always @(posedge clk) begin
    bad_opcode <= 1'b0;  // reset the bad opcode flag
    if (rst || stop) begin
      state <= ST_IDLE;
    end else begin
      case (state)
        ST_IDLE: begin
          if (start) begin
            dig_state <= dig_idle;  // save digital state at start
            pc        <= 11'b0;  // reset program counter
            cursor    <= next_cursor;  // set up delayed cursor
            state     <= ST_FETCH;  // give the memory time to fetch the new instruction
          end
        end

        ST_FETCH: begin
          // This state only serves as an extra delay step in case the
          // prefetched instruction can't be used (at state machine start or
          // after a jump, for instance).
          // The caller of this state has already set the program counter,
          // but the memory is still emitting the value associated with the
          // prefetched one. Once this cycle is done and the state machines
          // moves on to READ, the instruction at the desired address will
          // be emitted and latched into instr_q.
          state <= ST_READ;
        end

        ST_READ: begin
          // By this point, the read-ahead program counter has reached the
          // memory, which is sending the next instructions. During this cycle,
          // it's being latched into instr_q.
          // Stepping the program counter allows the next instruction
          // to be fetched while the currently latched one is executing,
          // saving a fetch cycle.
          pc <= pc + 1'b1;
          state <= ST_DECODE;
        end


        ST_DECODE: begin
          // jump the time cursor forward for the next operation
          cursor <= next_cursor;

          case (opcode)
            OP_WAIT: state <= ST_READ; // the cursor was already perturbed, so do nothing
            OP_DIG: begin
              // calculate and save the new state
              dig_state <= dig_new(dig_state, instr_q[31:16], instr_q[15:0]);

              // Proceed to the send state, which spins until there is a free
              // slot in the FIFO. Since the valid flag is true while in that state,
              // a ready signal automatically means that there was a successful handoff.
              state <= ST_SEND_DIG;
            end

            OP_GOTO: begin
              pc    <= instr_q[10:0];
              state <= ST_FETCH;
            end

            OP_END: begin
              // the internal state of the digital outputs is now idle
              dig_state <= dig_idle;
              // proceed to the "final send" state, which makes sure everything
              // is sent before returning to an idle state.
              state <= ST_SEND_END;
            end

            // Unknown instruction
            default: begin
              // raise flag for unknown opcode
              bad_opcode <= 1'b1;
              // undo the prefetch, so during debugging the pc points to the
              // illegal instruction
              pc <= pc - 1'b1;
              // return to idle
              state <= ST_IDLE;
            end
          endcase
        end

        ST_SEND_DIG: begin
          // Spin until there's a free slot in the digital FIFO.
          // The tx_valid flag is raised while in this state, so a pulse of
          // tx_ready counts as an acknowledgement of the handoff.
          // Always takes at least one cycle, so a READ is unnecessary.
          if (dig_tx_ready) begin
            // Step the program counter to fetch the next instruction while
            // the next decode step is running.
            pc <= pc + 1'b1;
            state <= ST_DECODE;
          end
        end

        ST_SEND_END: begin
          // Spin until there's a free slot in the digital FIFO.
          // Once this condition is met, return the decoder to idle.
          if (dig_tx_ready) state <= ST_IDLE;
          // Note: once the analog synth is impelmented, this should spin
          // until all synths have a free slot.
        end

        default: begin
          // this really shouldn't happen, but if it does, just go back to idle.
          state <= ST_IDLE;
        end

      endcase
    end
  end
endmodule
