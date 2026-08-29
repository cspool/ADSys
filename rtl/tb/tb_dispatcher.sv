`timescale 1ns/1ps
`include "include/m100_defs.svh"

module tb_dispatcher;
  localparam integer INSTR_W = 256;
  reg clk = 0;
  reg rst_n = 0;
  reg instr_valid;
  wire instr_ready;
  reg [INSTR_W-1:0] instr;
  reg [5:0] unit_ready;
  reg [8*16-1:0] counters;
  wire [5:0] issue_valid;
  wire [6*INSTR_W-1:0] issue_instr;
  wire [3:0] queue_count;

  always #5 clk = ~clk;

  instruction_dispatcher #(
    .INSTR_W(INSTR_W), .DEPTH(8), .UNITS(6), .COUNTERS(8), .COUNTER_W(16)
  ) dut (
    .clk_i(clk), .rst_ni(rst_n), .instr_valid_i(instr_valid),
    .instr_ready_o(instr_ready), .instr_i(instr), .unit_ready_i(unit_ready),
    .counters_i(counters), .issue_valid_o(issue_valid), .issue_instr_o(issue_instr),
    .queue_count_o(queue_count)
  );

  function [INSTR_W-1:0] make_instruction;
    input [2:0] unit_code;
    input monitor_enable;
    input [5:0] monitor_index;
    input [15:0] expected;
    begin
      make_instruction = 0;
      make_instruction[`M100_UNIT_MSB:`M100_UNIT_LSB] = unit_code;
      make_instruction[`M100_MONITOR_ENABLE_BIT] = monitor_enable;
      make_instruction[`M100_MONITOR_IDX_MSB:`M100_MONITOR_IDX_LSB] = monitor_index;
      make_instruction[`M100_EXPECTED_MSB:`M100_EXPECTED_LSB] = expected;
    end
  endfunction

  task push;
    input [INSTR_W-1:0] value;
    begin
      @(negedge clk); instr = value; instr_valid = 1;
      while (!instr_ready) @(negedge clk);
      @(posedge clk); #1 instr_valid = 0;
    end
  endtask

  initial begin
    instr_valid = 0; instr = 0; unit_ready = 6'h3f; counters = 0;
    repeat (3) @(posedge clk); rst_n = 1;
    push(make_instruction(`M100_UNIT_TCU, 1, 0, 1));
    push(make_instruction(`M100_UNIT_CVU, 0, 0, 0));
    @(negedge clk);
    if (!issue_valid[`M100_UNIT_CVU] || issue_valid[`M100_UNIT_TCU])
      $fatal(1, "different-unit out-of-order issue failed: %b", issue_valid);
    @(posedge clk);

    push(make_instruction(`M100_UNIT_DTDU, 1, 1, 1));
    push(make_instruction(`M100_UNIT_DTDU, 0, 0, 0));
    @(negedge clk);
    if (issue_valid[`M100_UNIT_DTDU])
      $fatal(1, "same-unit younger instruction bypassed blocked older instruction");

    counters[0*16 +: 16] = 1;
    #1;
    if (!issue_valid[`M100_UNIT_TCU]) $fatal(1, "TCU did not release after dependency");
    @(posedge clk);
    counters[1*16 +: 16] = 1;
    #1;
    if (!issue_valid[`M100_UNIT_DTDU]) $fatal(1, "DTDU older instruction did not release");
    $display("PASS tb_dispatcher");
    $finish;
  end
endmodule
