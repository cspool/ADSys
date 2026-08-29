`timescale 1ns/1ps
`include "include/m100_defs.svh"

module tb_dma;
  localparam integer DATA_W = 32;
  localparam integer ADDR_W = 16;
  reg clk = 0;
  reg rst_n = 0;
  reg cmd_valid;
  wire cmd_ready;
  reg [1:0] cmd_mode;
  reg [ADDR_W-1:0] src_base;
  reg [ADDR_W-1:0] dst_base;
  reg [7:0] length;
  reg [ADDR_W-1:0] src_stride;
  reg [ADDR_W-1:0] dst_stride;
  reg [DATA_W-1:0] fill_data;
  wire [7:0] index_position;
  reg [7:0] index_value;
  wire mem_req_valid;
  reg mem_req_ready;
  wire mem_req_write;
  wire [ADDR_W-1:0] mem_req_addr;
  wire [DATA_W-1:0] mem_req_wdata;
  reg mem_rsp_valid;
  reg [DATA_W-1:0] mem_rsp_rdata;
  wire done;
  wire busy;
  reg [DATA_W-1:0] memory [0:63];
  reg [7:0] indices [0:7];
  integer i;
  integer timeout;

  always #5 clk = ~clk;
  always @* index_value = indices[index_position];

  dma_engine #(
    .ADDR_W(ADDR_W), .DATA_W(DATA_W), .LENGTH_W(8), .INDEX_W(8)
  ) dut (
    .clk_i(clk), .rst_ni(rst_n), .cmd_valid_i(cmd_valid), .cmd_ready_o(cmd_ready),
    .cmd_mode_i(cmd_mode), .cmd_src_base_i(src_base), .cmd_dst_base_i(dst_base),
    .cmd_length_i(length), .cmd_src_stride_i(src_stride), .cmd_dst_stride_i(dst_stride),
    .cmd_fill_data_i(fill_data), .index_position_o(index_position), .index_i(index_value),
    .mem_req_valid_o(mem_req_valid), .mem_req_ready_i(mem_req_ready),
    .mem_req_write_o(mem_req_write), .mem_req_addr_o(mem_req_addr),
    .mem_req_wdata_o(mem_req_wdata), .mem_rsp_valid_i(mem_rsp_valid),
    .mem_rsp_rdata_i(mem_rsp_rdata), .done_o(done), .busy_o(busy)
  );

  always @(posedge clk) begin
    mem_rsp_valid <= 0;
    if (mem_req_valid && mem_req_ready) begin
      if (mem_req_write)
        memory[mem_req_addr >> 2] <= mem_req_wdata;
      else begin
        mem_rsp_valid <= 1;
        mem_rsp_rdata <= memory[mem_req_addr >> 2];
      end
    end
  end

  task run_command;
    input [1:0] mode;
    input [ADDR_W-1:0] source;
    input [ADDR_W-1:0] destination;
    input [7:0] beats;
    input [DATA_W-1:0] fill;
    begin
      @(negedge clk);
      cmd_mode = mode; src_base = source; dst_base = destination;
      length = beats; fill_data = fill; cmd_valid = 1;
      @(posedge clk); #1 cmd_valid = 0;
      timeout = 0;
      while (!done && timeout < 200) begin
        @(posedge clk); timeout = timeout + 1;
      end
      if (!done) $fatal(1, "DMA timeout mode %0d", mode);
    end
  endtask

  initial begin
    cmd_valid = 0; cmd_mode = 0; src_base = 0; dst_base = 0; length = 0;
    src_stride = 4; dst_stride = 4; fill_data = 0;
    mem_req_ready = 1; mem_rsp_valid = 0; mem_rsp_rdata = 0;
    for (i = 0; i < 64; i = i + 1) memory[i] = 32'h1000 + i;
    for (i = 0; i < 8; i = i + 1) indices[i] = i;
    repeat (3) @(posedge clk); rst_n = 1;

    run_command(`M100_DMA_LINEAR, 0, 32, 4, 0);
    for (i = 0; i < 4; i = i + 1)
      if (memory[8+i] != 32'h1000+i) $fatal(1, "linear DMA mismatch %0d", i);

    indices[0] = 3; indices[1] = 1;
    run_command(`M100_DMA_GATHER, 0, 64, 2, 0);
    if (memory[16] != 32'h1003 || memory[17] != 32'h1001)
      $fatal(1, "gather DMA mismatch");

    memory[20] = 32'haaaa; memory[21] = 32'hbbbb;
    indices[0] = 2; indices[1] = 0;
    run_command(`M100_DMA_SCATTER, 80, 96, 2, 0);
    if (memory[26] != 32'haaaa || memory[24] != 32'hbbbb)
      $fatal(1, "scatter DMA mismatch");

    run_command(`M100_DMA_FILL, 0, 128, 3, 32'h55aa55aa);
    if (memory[32] != 32'h55aa55aa || memory[33] != 32'h55aa55aa ||
        memory[34] != 32'h55aa55aa)
      $fatal(1, "fill DMA mismatch");
    $display("PASS tb_dma");
    $finish;
  end
endmodule

