// axi_bfm.vh - a minimal AXI4-Lite master, as tasks for testbenches.
//
// Include it inside a testbench module that declares clk and the signals awaddr, awvalid,
// awready, wdata, wstrb, wvalid, wready, bvalid, bready, araddr, arvalid, arready, rdata,
// rvalid and rready.
//
// The tasks change signals 1 ns after the rising edge and look at the answers on the
// falling edge, when everything has settled. That avoids races with the design.

task axi_write(input [18:0] addr, input [31:0] data, input [3:0] strb);
  reg aw_done, w_done, aw_hs, w_hs, b_done;
  begin
    @(posedge clk); #1;
    awaddr = addr; awvalid = 1'b1;
    wdata  = data; wstrb = strb; wvalid = 1'b1;
    bready = 1'b1;
    aw_done = 1'b0; w_done = 1'b0;
    while (!(aw_done && w_done)) begin
      @(negedge clk);
      aw_hs = awvalid && awready;
      w_hs  = wvalid && wready;
      @(posedge clk); #1;
      if (aw_hs) begin awvalid = 1'b0; aw_done = 1'b1; end
      if (w_hs)  begin wvalid  = 1'b0; w_done  = 1'b1; end
    end
    b_done = 1'b0;
    while (!b_done) begin
      @(negedge clk);
      if (bvalid) b_done = 1'b1;
      @(posedge clk); #1;
    end
    bready = 1'b0;
  end
endtask

task axi_read(input [18:0] addr, output [31:0] data);
  reg ar_done, r_done;
  begin
    @(posedge clk); #1;
    araddr = addr; arvalid = 1'b1; rready = 1'b1;
    ar_done = 1'b0;
    while (!ar_done) begin
      @(negedge clk);
      if (arready) ar_done = 1'b1;
      @(posedge clk); #1;
    end
    arvalid = 1'b0;
    r_done = 1'b0;
    while (!r_done) begin
      @(negedge clk);
      if (rvalid) begin r_done = 1'b1; data = rdata; end
      @(posedge clk); #1;
    end
    rready = 1'b0;
  end
endtask
