`timescale 1ns/1ps

module tb_program_replay;
  localparam integer INSTR_W = 256;
  localparam integer COUNTERS = 8;
  reg clk = 0;
  reg rst_n = 0;
  reg instr_valid;
  wire instr_ready;
  reg [INSTR_W-1:0] instr;
  wire [5:0] issue_mask;
  wire [5:0] done_mask;
  wire busy;
  wire [3:0] queue_count;
  wire [COUNTERS*16-1:0] counters;
  reg [INSTR_W-1:0] program_mem [0:255];
  integer program_count;
  integer feed_index;
  integer cycle_count;
  integer timeout;
  reg sampled_accept;
  reg [5:0] sampled_issue;
  reg [1023:0] program_path;
  reg [1023:0] vcd_path;

  always #5 clk = ~clk;

  tpb_orchestrator #(
    .QUEUE_DEPTH(8), .COUNTERS(COUNTERS)
  ) dut (
    .clk_i(clk), .rst_ni(rst_n), .instr_valid_i(instr_valid),
    .instr_ready_o(instr_ready), .instr_i(instr),
    .csu_request_valid_o(), .csu_request_ready_i(1'b0),
    .csu_request_instr_o(), .csu_done_i(1'b0),
    .clear_counter_valid_i(1'b0), .clear_counter_index_i(3'd0),
    .issue_mask_o(issue_mask), .done_mask_o(done_mask), .busy_o(busy),
    .queue_count_o(queue_count), .counters_o(counters)
  );

  always @(negedge clk) begin
    if (!rst_n) begin
      instr_valid = 0;
      instr = 0;
    end else if (feed_index < program_count && instr_ready) begin
      instr_valid = 1;
      instr = program_mem[feed_index];
      feed_index = feed_index + 1;
    end else begin
      instr_valid = 0;
    end
  end

  always @(posedge clk) begin
    if (rst_n) begin
      sampled_accept = instr_valid && instr_ready;
      sampled_issue = issue_mask;
      #1;
      $display("TRACE,%0d,%0d,%0h,%0h,%0d,%0d,%0d,%0d,%0d,%0d,%0d",
               cycle_count, sampled_accept, sampled_issue, done_mask, queue_count,
               counters[0*16 +: 16], counters[1*16 +: 16],
               counters[2*16 +: 16], counters[3*16 +: 16],
               counters[4*16 +: 16], counters[5*16 +: 16]);
      cycle_count = cycle_count + 1;
      timeout = timeout + 1;
      if (feed_index >= program_count && !busy && queue_count == 0 && done_mask == 0 &&
          cycle_count > 1) begin
        $display("PASS tb_program_replay cycles=%0d", cycle_count);
        $finish;
      end
      if (timeout > 10000) $fatal(1, "program replay timeout");
    end
  end

  initial begin
    if (!$value$plusargs("PROGRAM=%s", program_path))
      $fatal(1, "missing +PROGRAM=<memh>");
    if (!$value$plusargs("COUNT=%d", program_count))
      $fatal(1, "missing +COUNT=<instructions>");
    if ($value$plusargs("VCD=%s", vcd_path)) begin
      $dumpfile(vcd_path);
      $dumpvars(0, tb_program_replay);
    end
    $readmemh(program_path, program_mem, 0, program_count-1);
    instr_valid = 0; instr = 0; feed_index = 0; cycle_count = 0; timeout = 0;
    repeat (4) @(posedge clk);
    @(negedge clk); rst_n = 1;
  end
endmodule
