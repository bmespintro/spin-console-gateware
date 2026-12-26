`timescale 1ns / 1ps
// axil_bridge.v - AXI4-Lite slave -> simple register bus.
//
// Write: wr_en is high for one cycle with wr_addr / wr_data / wr_strb.
// Read:  rd_en is high for one cycle with rd_addr. The user logic must register
//        rd_data on that same clock edge (e.g. "if (rd_en) rd_data <= ...;"),
//        so rd_data is valid in the cycle after rd_en. Block RAM outputs fit this.
// One transaction at a time; responses are always OKAY.
module axil_bridge #(
  parameter integer AW = 16                 // byte-address width of the window
)(
  input  wire          aclk,
  input  wire          aresetn,
  // AXI4-Lite slave
  input  wire [AW-1:0] s_axi_awaddr,
  input  wire          s_axi_awvalid,
  output reg           s_axi_awready,
  input  wire [31:0]   s_axi_wdata,
  input  wire [3:0]    s_axi_wstrb,
  input  wire          s_axi_wvalid,
  output reg           s_axi_wready,
  output wire [1:0]    s_axi_bresp,
  output reg           s_axi_bvalid,
  input  wire          s_axi_bready,
  input  wire [AW-1:0] s_axi_araddr,
  input  wire          s_axi_arvalid,
  output reg           s_axi_arready,
  output reg  [31:0]   s_axi_rdata,
  output wire [1:0]    s_axi_rresp,
  output reg           s_axi_rvalid,
  input  wire          s_axi_rready,
  // simple register bus
  output reg           wr_en,
  output reg  [AW-1:0] wr_addr,
  output reg  [31:0]   wr_data,
  output reg  [3:0]    wr_strb,
  output reg           rd_en,
  output reg  [AW-1:0] rd_addr,
  input  wire [31:0]   rd_data
);
  assign s_axi_bresp = 2'b00;
  assign s_axi_rresp = 2'b00;

  // ---------------- write channel ----------------
  // Wait until address AND data are both valid, raise both READYs for one
  // cycle (the handshake), then answer with BVALID.
  always @(posedge aclk) begin
    if (!aresetn) begin
      s_axi_awready <= 1'b0;
      s_axi_wready  <= 1'b0;
      s_axi_bvalid  <= 1'b0;
      wr_en         <= 1'b0;
    end else begin
      wr_en <= 1'b0;

      if (!s_axi_awready && s_axi_awvalid && s_axi_wvalid && !s_axi_bvalid) begin
        s_axi_awready <= 1'b1;
        s_axi_wready  <= 1'b1;
      end else begin
        s_axi_awready <= 1'b0;
        s_axi_wready  <= 1'b0;
      end

      if (s_axi_awready && s_axi_awvalid && s_axi_wready && s_axi_wvalid) begin
        wr_en        <= 1'b1;               // handshake done: pass the write on
        wr_addr      <= s_axi_awaddr;
        wr_data      <= s_axi_wdata;
        wr_strb      <= s_axi_wstrb;
        s_axi_bvalid <= 1'b1;
      end else if (s_axi_bvalid && s_axi_bready) begin
        s_axi_bvalid <= 1'b0;
      end
    end
  end

  // ---------------- read channel ----------------
  reg rd_busy;   // between address handshake and RVALID
  reg rd_en_d;   // rd_en delayed: rd_data is valid now

  always @(posedge aclk) begin
    if (!aresetn) begin
      s_axi_arready <= 1'b0;
      s_axi_rvalid  <= 1'b0;
      rd_en         <= 1'b0;
      rd_en_d       <= 1'b0;
      rd_busy       <= 1'b0;
    end else begin
      rd_en   <= 1'b0;
      rd_en_d <= rd_en;

      if (!s_axi_arready && s_axi_arvalid && !rd_busy && !s_axi_rvalid)
        s_axi_arready <= 1'b1;
      else
        s_axi_arready <= 1'b0;

      if (s_axi_arready && s_axi_arvalid) begin
        rd_en   <= 1'b1;
        rd_addr <= s_axi_araddr;
        rd_busy <= 1'b1;
      end

      if (rd_en_d) begin
        s_axi_rdata  <= rd_data;
        s_axi_rvalid <= 1'b1;
        rd_busy      <= 1'b0;
      end else if (s_axi_rvalid && s_axi_rready) begin
        s_axi_rvalid <= 1'b0;
      end
    end
  end
endmodule
