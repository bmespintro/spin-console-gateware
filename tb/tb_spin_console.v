`timescale 1ns / 1ps
// tb_spin_console.v - checks the registers through the AXI port, as the CPU sees them.
//
// "make sim" looks for the line that starts with PASS, so an aborted run counts as failed.
module tb_spin_console;
  localparam integer VERSION = 32'h0001_0203;   // 1.2.3

  // register addresses, see rtl/registers.v
  localparam [18:0] ID        = 19'h0_0000,
                    DNA_LO    = 19'h0_0004,
                    DNA_HI    = 19'h0_0008,
                    LED       = 19'h0_0030,
                    VERSION_R = 19'h0_006C,
                    T_NOW_LO  = 19'h1_0020,
                    T_NOW_HI  = 19'h1_0024,
                    IDLE_DIG  = 19'h1_0048,
                    OUT_STATE = 19'h1_0054;

  reg clk = 1'b0;
  always #4 clk = ~clk;                         // 125 MHz
  reg aresetn = 1'b0;

  // signals of the AXI4-Lite master in axi_bfm.vh
  reg  [18:0] awaddr = 0, araddr = 0;
  reg         awvalid = 0, wvalid = 0, bready = 0, arvalid = 0, rready = 0;
  reg  [31:0] wdata = 0;
  reg  [3:0]  wstrb = 0;
  wire        awready, wready, bvalid, arready, rvalid;
  wire [1:0]  bresp, rresp;
  wire [31:0] rdata;
  wire [7:0]  led;
  wire [7:0]  dio;
  integer i;

  spin_console #(.GATEWARE_VERSION(VERSION), .RELEASE(1)) dut (
    .aclk(clk), .aresetn(aresetn),
    .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
    .s_axi_wdata(wdata), .s_axi_wstrb(wstrb), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
    .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
    .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
    .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
    .led_o(led), .dio_o(dio)
  );

  // the same registers in a development build, listening to the same reads
  wire [31:0] dev_data;
  registers #(.GATEWARE_VERSION(VERSION), .RELEASE(0)) dev_build (
    .clk(clk), .rst(!aresetn),
    .wr_en(1'b0), .wr_addr(19'd0), .wr_data(32'd0), .wr_strb(4'd0),
    .rd_en(dut.rd_en), .rd_addr(dut.rd_addr), .rd_data(dev_data),
    .dna(57'd0), .led_status(4'd0), .led_user(),
    .t_now(48'd0), .out_state(16'd0), .idle_dig()
  );

  `include "axi_bfm.vh"

  integer errors = 0;

  task check(input [255:0] what, input [31:0] got, input [31:0] expected);
    begin
      if (got === expected) begin
        $display("ok   %0s = 0x%08h", what, got);
      end else begin
        $display("FAIL %0s: got 0x%08h, expected 0x%08h", what, got, expected);
        errors = errors + 1;
      end
    end
  endtask

  reg [31:0] v, lo, hi, t0, t1;

  initial begin
    $dumpfile("tb_spin_console.vcd");
    $dumpvars(0, tb_spin_console);
    repeat (5) @(posedge clk);
    #1 aresetn = 1'b1;

    // identification; writing to it must change nothing
    axi_read(ID, v);        check("ID of a release", v, 32'h5350_4301);
    check("ID of a development build", dev_data, 32'h5350_4300);
    axi_read(VERSION_R, v); check("VERSION", v, VERSION);
    axi_write(ID, 32'hFFFF_FFFF, 4'hF);
    axi_write(VERSION_R, 32'hFFFF_FFFF, 4'hF);
    axi_read(ID, v);        check("ID after a write", v, 32'h5350_4301);
    axi_read(VERSION_R, v); check("VERSION after a write", v, VERSION);

    // the device DNA reads 0 until all 57 bits have arrived
    axi_read(DNA_LO, v);    check("DNA_LO too early", v, 32'h0);
    repeat (57 * 16) @(posedge clk);
    axi_read(DNA_LO, v);    check("DNA_LO", v, 32'h89AB_CDEF);
    axi_read(DNA_HI, v);    check("DNA_HI", v, 32'h0123_4567);

    // LEDs 3:0 belong to the CPU, 7:4 show the status and are write-protected
    axi_write(LED, 32'hFFFF_FFF5, 4'hF);
    axi_read(LED, v);       check("LED", v, 32'h0000_0005);
    check("LED pins", {24'd0, led}, 32'h05);
    @(negedge clk) dut.t_now = 48'h0000_0400_0000;
    axi_write(LED, 32'h0000_000A, 4'hF);
    axi_read(LED, v);       check("LED with the clock LED on", v, 32'h0000_008A);
    check("LED pins", {24'd0, led}, 32'h8A);

    // the idle state reaches the digital state
    axi_read(IDLE_DIG, v);  check("IDLE_DIG after reset", v, 32'h0);
    // Check dio one pin at a time, so that swapped pins show up
    for (i = 0; i < 8; i = i + 1) begin
        axi_write(IDLE_DIG, 32'd1 << i, 4'hF);
        @(posedge clk) #1;              // the pin register follows one cycle later
        check("DIO pin", {24'd0, dio}, 32'd1 << i);
    end
    axi_write(IDLE_DIG, 32'hDEAD_12A5, 4'hF);
    // Check that the idle state propagated to the dio pins
    @(posedge clk) #1; 
    check("DIO pins", {24'd0, dio}, 32'hA5);
    axi_read(IDLE_DIG, v);  check("IDLE_DIG", v, 32'h0000_12A5);
    axi_read(OUT_STATE, v); check("OUT_STATE", v, 32'h0000_12A5);
    axi_write(IDLE_DIG, 32'h0000_00FF, 4'b0001);
    axi_read(IDLE_DIG, v);  check("IDLE_DIG after a byte write", v, 32'h0000_12A5);

    // addresses without a register are answered and change nothing
    axi_read(19'h0_0048, v); check("IDLE_DIG in the wrong block", v, 32'h0);
    axi_read(19'h1_1048, v); check("IDLE_DIG + 4 KB", v, 32'h0);
    axi_write(19'h5_0048, 32'h0, 4'hF);
    axi_write(19'h1_0030, 32'h0, 4'hF);
    axi_read(IDLE_DIG, v);   check("IDLE_DIG after stray writes", v, 32'h0000_12A5);
    axi_read(LED, v);        check("LED after stray writes", v, 32'h0000_008A);

    // the clock counts every cycle: compare it with the simulation time
    axi_read(T_NOW_LO, t0); lo = $time / 8;
    repeat (1000) @(posedge clk);
    axi_read(T_NOW_LO, t1); hi = $time / 8;
    check("cycles between two reads", t1 - t0, hi - lo);

    // both halves belong together, even if the lower one overflows between the reads
    @(negedge clk) dut.t_now = 48'h0007_FFFF_FFFC;
    axi_read(T_NOW_LO, lo);
    repeat (20) @(posedge clk);
    axi_read(T_NOW_HI, hi);
    check("overflow happened", {16'd0, dut.t_now[47:32]}, 32'h8);
    check("T_NOW_HI", hi, lo[31] ? 32'h7 : 32'h8);

    if (errors == 0) $display("PASS tb_spin_console");
    else             $display("FAILED tb_spin_console: %0d errors", errors);
    $finish;
  end

  // an access without an answer would freeze the CPU; here it ends the simulation
  initial begin
    #100_000;
    $display("FAILED tb_spin_console: timeout, probably an AXI access without an answer");
    $finish;
  end
endmodule
