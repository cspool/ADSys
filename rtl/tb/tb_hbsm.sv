`timescale 1ns/1ps

module tb_hbsm;
  localparam integer REQUESTERS = 2;
  localparam integer DATA_W = 32;
  localparam integer ADDR_W = 8;
  reg clk = 0;
  reg rst_n = 0;
  reg [REQUESTERS-1:0] req_valid;
  reg [REQUESTERS-1:0] req_write;
  reg [REQUESTERS*ADDR_W-1:0] req_addr;
  reg [REQUESTERS*DATA_W-1:0] req_wdata;
  reg [REQUESTERS*(DATA_W/8)-1:0] req_wstrb;
  wire [REQUESTERS-1:0] req_ready;
  wire [REQUESTERS-1:0] rsp_valid;
  reg [REQUESTERS-1:0] rsp_ready;
  wire [REQUESTERS*DATA_W-1:0] rsp_rdata;
  integer accepted;
  integer cycles;

  always #5 clk = ~clk;

  banked_hbsm #(
    .TOTAL_BYTES(256),
    .BANKS(4),
    .REQUESTERS(REQUESTERS),
    .DATA_W(DATA_W),
    .ADDR_W(ADDR_W)
  ) dut (
    .clk_i(clk), .rst_ni(rst_n),
    .req_valid_i(req_valid), .req_write_i(req_write),
    .req_addr_i(req_addr), .req_wdata_i(req_wdata), .req_wstrb_i(req_wstrb),
    .req_ready_o(req_ready), .rsp_valid_o(rsp_valid),
    .rsp_ready_i(rsp_ready), .rsp_rdata_o(rsp_rdata)
  );

  task write_word;
    input integer requester;
    input [ADDR_W-1:0] address;
    input [DATA_W-1:0] data;
    input [DATA_W/8-1:0] strobe;
    begin
      @(negedge clk);
      req_valid[requester] = 1;
      req_write[requester] = 1;
      req_addr[requester*ADDR_W +: ADDR_W] = address;
      req_wdata[requester*DATA_W +: DATA_W] = data;
      req_wstrb[requester*(DATA_W/8) +: DATA_W/8] = strobe;
      while (!req_ready[requester]) @(negedge clk);
      @(posedge clk);
      #1 req_valid[requester] = 0;
    end
  endtask

  task read_check;
    input integer requester;
    input [ADDR_W-1:0] address;
    input [DATA_W-1:0] expected;
    begin
      @(negedge clk);
      req_valid[requester] = 1;
      req_write[requester] = 0;
      req_addr[requester*ADDR_W +: ADDR_W] = address;
      while (!req_ready[requester]) @(negedge clk);
      @(posedge clk);
      #1 req_valid[requester] = 0;
      while (!rsp_valid[requester]) @(posedge clk);
      #1;
      if (rsp_rdata[requester*DATA_W +: DATA_W] !== expected)
        $fatal(1, "read mismatch: got %h expected %h",
               rsp_rdata[requester*DATA_W +: DATA_W], expected);
      @(posedge clk);
    end
  endtask

  initial begin
    req_valid = 0; req_write = 0; req_addr = 0; req_wdata = 0;
    req_wstrb = {(REQUESTERS*(DATA_W/8)){1'b1}};
    rsp_ready = {REQUESTERS{1'b1}};
    repeat (3) @(posedge clk);
    rst_n = 1;
    write_word(0, 8'h00, 32'h11223344, 4'hf);
    read_check(1, 8'h00, 32'h11223344);
    write_word(0, 8'h00, 32'haa00cc00, 4'b1010);
    read_check(1, 8'h00, 32'haa22cc44);

    @(negedge clk);
    req_valid = 2'b11;
    req_write = 2'b11;
    req_addr[0 +: ADDR_W] = 8'h00;
    req_addr[ADDR_W +: ADDR_W] = 8'h10;
    req_wdata[0 +: DATA_W] = 32'hdeadbeef;
    req_wdata[DATA_W +: DATA_W] = 32'hcafef00d;
    accepted = 0;
    cycles = 0;
    while (accepted != 2'b11 && cycles < 4) begin
      @(posedge clk);
      #1;
      if ((req_ready & ~accepted) == 2'b11)
        $fatal(1, "same-bank requests both granted");
      accepted = accepted | req_ready;
      @(negedge clk);
      req_valid = req_valid & ~accepted;
      cycles = cycles + 1;
    end
    if (accepted != 2'b11) $fatal(1, "round-robin arbitration starved a requester");
    req_valid = 0;
    $display("PASS tb_hbsm");
    $finish;
  end
endmodule

