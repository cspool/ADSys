`timescale 1ns/1ps
`include "include/m100_defs.svh"

module tb_cycle_system;
  localparam integer CLUSTERS = 2;
  localparam integer TPBS_PER_CLUSTER = 2;
  localparam integer TOTAL_TPBS = 4;
  reg clk = 0;
  reg rst_n = 0;
  reg command_valid;
  wire command_ready;
  reg [255:0] command;
  reg barrier_start;
  reg [CLUSTERS-1:0] barrier_mask;
  wire barrier_done;
  wire [CLUSTERS-1:0] cluster_idle;
  wire [TOTAL_TPBS-1:0] tpb_busy;
  wire [TOTAL_TPBS*6-1:0] issue_mask;
  wire [TOTAL_TPBS*6-1:0] done_mask;
  integer cycle;
  integer issue_cycle;
  integer done_cycle;

  always #5 clk = ~clk;

  m100_cycle_system #(
    .CLUSTERS(CLUSTERS), .TPBS_PER_CLUSTER(TPBS_PER_CLUSTER),
    .QUEUE_DEPTH(4), .COUNTERS(8), .HBSM_BYTES_PER_TPB(4096),
    .ENABLE_DATAPATH(0)
  ) dut (
    .clk_i(clk), .rst_ni(rst_n), .command_valid_i(command_valid),
    .command_ready_o(command_ready), .command_i(command),
    .barrier_start_i(barrier_start), .barrier_mask_i(barrier_mask),
    .barrier_done_o(barrier_done), .cluster_idle_o(cluster_idle),
    .tpb_busy_o(tpb_busy), .issue_mask_o(issue_mask), .done_mask_o(done_mask)
  );

  always @(posedge clk) begin
    if (rst_n) begin
      if (issue_mask[0*6 + `M100_UNIT_TCU] && issue_cycle < 0)
        issue_cycle = cycle;
      if (done_mask[0*6 + `M100_UNIT_TCU] && done_cycle < 0)
        done_cycle = cycle;
      cycle = cycle + 1;
    end
  end

  initial begin
    command_valid = 0; command = 0; barrier_start = 0; barrier_mask = 0;
    cycle = 0; issue_cycle = -1; done_cycle = -1;
    command[`M100_UNIT_MSB:`M100_UNIT_LSB] = `M100_UNIT_TCU;
    command[`M100_WORK_MSB:`M100_WORK_LSB] = 2;
    command[`M100_UPDATE_ENABLE_BIT] = 1;
    command[`M100_UPDATE_AMOUNT_MSB:`M100_UPDATE_AMOUNT_LSB] = 1;
    command[`M100_DEST_LSB +: 64] = 64'h1;
    repeat (4) @(posedge clk); rst_n = 1;
    @(negedge clk); command_valid = 1;
    while (!command_ready) @(negedge clk);
    @(posedge clk); #1 command_valid = 0;
    while (!(|tpb_busy)) @(posedge clk);
    @(negedge clk); barrier_mask = 2'b01; barrier_start = 1;
    @(posedge clk); #1 barrier_start = 0;
    while (!barrier_done && cycle < 80) @(posedge clk);
    if (!barrier_done) $fatal(1, "system barrier timeout");
    if (issue_cycle < 4) $fatal(1, "ICB instruction issued too early: cycle %0d", issue_cycle);
    if (done_cycle <= issue_cycle) $fatal(1, "completion did not follow issue");
    if (!cluster_idle[0]) $fatal(1, "cluster not idle after barrier");
    $display("PASS tb_cycle_system issue=%0d done=%0d", issue_cycle, done_cycle);
    $finish;
  end
endmodule

