`timescale 1ns / 1ps
// digitalio.v - digital output synthesiser
//
// This module receives a FIFO with states and deadlines (not implemented yet)
// and returns the generated 16-bit state.
module digitalio(
    input  wire        clk,
    input  wire        rst,
    input  wire [47:0] t_now,
    input  wire [15:0] idle,

    
    output wire [15:0] out
);
    
    // Shut up the linter about unused wires
    wire unused = &{1'b0, clk, rst, t_now};
    
    // The synthesiser logic doesn't exist yet, so just give back the idle state
    assign out = idle;
    
endmodule
