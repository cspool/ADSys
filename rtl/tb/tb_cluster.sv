`timescale 1ns/1ps
`include "include/m100_defs.svh"

module tb_cluster;
  localparam integer INSTR_W = 256;
  reg clk = 0;
  reg rst_n = 0;
  reg instr_valid;
  wire instr_ready;
  reg [INSTR_W-1:0] instr;
  reg [3:0] destination;
  wire [3:0] tpb_busy;
  wire [23:0] issue_mask;
  wire [23:0] done_mask;
  wire cluster_idle;
  integer tcu_issues;
  integer cvu_issues;
  integer csu_issues;
  integer tcu_dones;
  integer cvu_dones;
  integer csu_dones;
  integer cycle_count;
  integer tpb;
  integer csu_done_this_cycle;

  always #5 clk = ~clk;

  tpb_cluster #(
    .TPBS(4), .QUEUE_DEPTH(8), .COUNTERS(8),
    .HBSM_BYTES_PER_TPB(4096), .ENABLE_DATAPATH(0)
  ) dut (
    .clk_i(clk), .rst_ni(rst_n), .instr_valid_i(instr_valid),
    .instr_ready_o(instr_ready), .instr_i(instr), .destination_i(destination),
    .clear_counter_valid_i(1'b0), .clear_counter_index_i(3'd0),
    .tpb_busy_o(tpb_busy), .issue_mask_o(issue_mask), .done_mask_o(done_mask),
    .cluster_idle_o(cluster_idle)
  );

  function [INSTR_W-1:0] make_instruction;
    input [2:0] unit_code;
    input monitor_enable;
    input [5:0] monitor_index;
    input [15:0] expected;
    input [5:0] update_index;
    input [31:0] work_cycles;
    begin
      make_instruction = 0;
      make_instruction[`M100_UNIT_MSB:`M100_UNIT_LSB] = unit_code;
      make_instruction[`M100_MONITOR_ENABLE_BIT] = monitor_enable;
      make_instruction[`M100_MONITOR_IDX_MSB:`M100_MONITOR_IDX_LSB] = monitor_index;
      make_instruction[`M100_EXPECTED_MSB:`M100_EXPECTED_LSB] = expected;
      make_instruction[`M100_UPDATE_ENABLE_BIT] = 1;
      make_instruction[`M100_UPDATE_IDX_MSB:`M100_UPDATE_IDX_LSB] = update_index;
      make_instruction[`M100_UPDATE_AMOUNT_MSB:`M100_UPDATE_AMOUNT_LSB] = 1;
      make_instruction[`M100_WORK_MSB:`M100_WORK_LSB] = work_cycles;
    end
  endfunction

  task send_instruction;
    input [INSTR_W-1:0] value;
    begin
      @(negedge clk); instr = value; instr_valid = 1;
      while (!instr_ready) @(negedge clk);
      @(posedge clk); #1 instr_valid = 0;
    end
  endtask

  always @(posedge clk) begin
    if (rst_n) begin
      csu_done_this_cycle = 0;
      for (tpb = 0; tpb < 4; tpb = tpb + 1) begin
        if (issue_mask[tpb*6 + `M100_UNIT_TCU]) tcu_issues = tcu_issues + 1;
        if (issue_mask[tpb*6 + `M100_UNIT_CVU]) cvu_issues = cvu_issues + 1;
        if (issue_mask[tpb*6 + `M100_UNIT_CSU]) csu_issues = csu_issues + 1;
        if (done_mask[tpb*6 + `M100_UNIT_TCU]) tcu_dones = tcu_dones + 1;
        if (done_mask[tpb*6 + `M100_UNIT_CVU]) cvu_dones = cvu_dones + 1;
        if (done_mask[tpb*6 + `M100_UNIT_CSU]) begin
          csu_dones = csu_dones + 1;
          csu_done_this_cycle = csu_done_this_cycle + 1;
        end
      end
      if (csu_done_this_cycle > 1)
        $fatal(1, "shared cluster CPU completed multiple requests in one cycle");
    end
  end

  initial begin
    instr_valid = 0; instr = 0; destination = 4'b0011;
    tcu_issues = 0; cvu_issues = 0; csu_issues = 0;
    tcu_dones = 0; cvu_dones = 0; csu_dones = 0; cycle_count = 0;
    repeat (4) @(posedge clk); rst_n = 1;
    send_instruction(make_instruction(`M100_UNIT_TCU, 0, 0, 0, 0, 3));
    send_instruction(make_instruction(`M100_UNIT_CVU, 1, 0, 1, 1, 2));
    send_instruction(make_instruction(`M100_UNIT_CSU, 1, 1, 1, 2, 2));
    while ((!cluster_idle || tcu_dones < 2 || cvu_dones < 2 || csu_dones < 2) &&
           cycle_count < 100) begin
      @(posedge clk); cycle_count = cycle_count + 1;
    end
    if (cycle_count >= 100)
      $fatal(1, "cluster integration timeout issue=%0d/%0d/%0d done=%0d/%0d/%0d busy=%b",
             tcu_issues, cvu_issues, csu_issues, tcu_dones, cvu_dones, csu_dones, tpb_busy);
    if (tcu_issues != 2 || cvu_issues != 2 || csu_issues != 2 ||
        tcu_dones != 2 || cvu_dones != 2 || csu_dones != 2)
      $fatal(1, "cluster counts issue=%0d/%0d/%0d done=%0d/%0d/%0d",
             tcu_issues, cvu_issues, csu_issues, tcu_dones, cvu_dones, csu_dones);
    $display("PASS tb_cluster cycles=%0d", cycle_count);
    $finish;
  end
endmodule
