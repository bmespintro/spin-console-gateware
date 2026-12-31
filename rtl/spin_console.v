`timescale 1ns / 1ps
// spin_console.v - top module of the spin-console logic.
//
// The Zynq processor, the PLL and the reset block around it are set up in
// tcl/block_design.tcl. Everything here runs on one clock, the 125 MHz ADC clock.
//
// So far this only contains the time base and the registers. The digital outputs do not
// exist yet, so the digital state is always the idle state.
module spin_console #(
  // Set by the build from the git tags, see scripts/version.py
  parameter integer GATEWARE_VERSION = 0,  // value of the VERSION register
  parameter integer RELEASE          = 0   // lowest bit of the ID register
) (
  input  wire        aclk,
  input  wire        aresetn,        // synchronous, active low

  // AXI4-Lite slave: a 512 KB window at 0x4000_0000 on the ARM's M_AXI_GP0 port
  input  wire [18:0] s_axi_awaddr,
  input  wire        s_axi_awvalid,
  output wire        s_axi_awready,
  input  wire [31:0] s_axi_wdata,
  input  wire [3:0]  s_axi_wstrb,
  input  wire        s_axi_wvalid,
  output wire        s_axi_wready,
  output wire [1:0]  s_axi_bresp,
  output wire        s_axi_bvalid,
  input  wire        s_axi_bready,
  input  wire [18:0] s_axi_araddr,
  input  wire        s_axi_arvalid,
  output wire        s_axi_arready,
  output wire [31:0] s_axi_rdata,
  output wire [1:0]  s_axi_rresp,
  output wire        s_axi_rvalid,
  input  wire        s_axi_rready,

  // board
  output wire [7:0]  led_o,
  output wire [7:0]  dio_o
);
  // ---------------- AXI4-Lite to a simple register bus ----------------
  wire wr_en, rd_en;
  wire [18:0] wr_addr, rd_addr;
  wire [31:0] wr_data, rd_data;
  wire [3:0] wr_strb;

  axil_bridge #(
    .AW(19)
  ) bridge (
    .aclk(aclk),
    .aresetn(aresetn),
    .s_axi_awaddr(s_axi_awaddr),
    .s_axi_awvalid(s_axi_awvalid),
    .s_axi_awready(s_axi_awready),
    .s_axi_wdata(s_axi_wdata),
    .s_axi_wstrb(s_axi_wstrb),
    .s_axi_wvalid(s_axi_wvalid),
    .s_axi_wready(s_axi_wready),
    .s_axi_bresp(s_axi_bresp),
    .s_axi_bvalid(s_axi_bvalid),
    .s_axi_bready(s_axi_bready),
    .s_axi_araddr(s_axi_araddr),
    .s_axi_arvalid(s_axi_arvalid),
    .s_axi_arready(s_axi_arready),
    .s_axi_rdata(s_axi_rdata),
    .s_axi_rresp(s_axi_rresp),
    .s_axi_rvalid(s_axi_rvalid),
    .s_axi_rready(s_axi_rready),
    .wr_en(wr_en),
    .wr_addr(wr_addr),
    .wr_data(wr_data),
    .wr_strb(wr_strb),
    .rd_en(rd_en),
    .rd_addr(rd_addr),
    .rd_data(rd_data)
  );

  // ---------------- time base ----------------
  // One count is one clock cycle, 8 ns. 48 bits last 26 days before they wrap.
  reg [47:0] t_now;

  always @(posedge aclk) begin
    if (!aresetn) t_now <= 48'd0;  // reset clock on reset signal
    else t_now <= t_now + 1'b1;  // increment otherwise
  end

  // ---------------- LEDs ----------------
  // The lower four belong to the CPU, the upper four show the status of our logic.
  // LED 7 blinks about once per second while the 125 MHz clock runs, others are 0 for now.
  // LED 6 will show a running sequence, LED 5 an error, and LED 4 is still free.
  wire [3:0] led_status = {t_now[26], 3'b000};
  wire [3:0] led_user;

  // concatenate the user and system LED wires for the output
  assign led_o = {led_status, led_user};

  // ---------------- registers ----------------
  // Connect the device DNA to the dna wire
  wire [56:0] dna;
  device_dna dna_reader (
    .clk(aclk),
    .rst(!aresetn),
    .dna(dna)
  );

  // digital outputs
  wire [15:0] dig_idle;
  wire [15:0] dig_out;
  reg  [ 7:0] dig_phys;

  wire dig_ready, dig_stop, dig_commit, dig_late;
  wire [47:0] dig_deadline;
  wire [15:0] dig_set;
  wire [ 9:0] dig_level;


  digital_channel #(
    .ADDR_BITS(4)
  ) dig_synth (
    .clk(aclk),
    .rst(!aresetn),
    .stop(dig_stop),
    .t_now(t_now),
    .idle(dig_idle),
    .rx({dig_deadline, dig_set}),
    .rx_valid(dig_commit),
    .rx_ready(dig_ready),
    .level(dig_level),
    .out(dig_out),
    .late(dig_late)
  );

  // Store the DIO state on clock edges
  initial dig_phys = 8'h0;
  always @(posedge aclk) begin
    dig_phys <= dig_out[7:0];
    //digital_virt <= digital_out[15:8];
  end

  assign dio_o = dig_phys;

  // Make sure the register handler and the program memory don't fight over
  // the readout wire. Since they both return 0 for invalid addresses and
  // their address spaces don't overlab, OR-ing them is enough.
  wire [31:0] rd_register, rd_memory;
  assign rd_data = rd_register | rd_memory;

  // tie the config wires into the register handler
  registers #(
    .GATEWARE_VERSION(GATEWARE_VERSION),
    .RELEASE(RELEASE)
  ) regs (
    .clk(aclk),
    .rst(!aresetn),
    .wr_en(wr_en),
    .wr_addr(wr_addr),
    .wr_data(wr_data),
    .wr_strb(wr_strb),
    .rd_en(rd_en),
    .rd_addr(rd_addr),
    .rd_data(rd_register),
    .dna(dna),
    .led_status(led_status),
    .led_user(led_user),
    .t_now(t_now),
    .dig_state(dig_out),
    .dig_idle(dig_idle),
    .dig_ready(dig_ready),
    .dig_level(dig_level),
    .dig_deadline(dig_deadline),
    .dig_set(dig_set),
    .dig_stop(dig_stop),
    .dig_commit(dig_commit),
    .dig_late(dig_late)
  );

  wire [127:0] instr;
  wire unused = &{1'b0, instr};

  program_memory program_memory (
    .clk        (aclk),
    .wr_en      (wr_en),
    .wr_addr    (wr_addr),
    .wr_data    (wr_data),
    .wr_strb    (wr_strb),
    .rd_addr    (rd_addr),
    .rd_data    (rd_memory),
    .running    (1'b0),       // Never running for now
    .pc         (11'd0),
    .instruction(instr)
  );
endmodule
