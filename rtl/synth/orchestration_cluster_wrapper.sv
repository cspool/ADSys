`include "include/m100_defs.svh"

module orchestration_cluster_wrapper #(
  parameter integer TPBS = 2,
  parameter integer INSTR_W = `M100_INSTR_W,
  parameter integer QUEUE_DEPTH = 2,
  parameter integer COUNTERS = 4,
  parameter integer COUNTER_W = `M100_COUNTER_W
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  instr_valid_i,
  output wire                                  instr_ready_o,
  input  wire [INSTR_W-1:0]                   instr_i,
  input  wire [TPBS-1:0]                     destination_i,
  output wire [TPBS-1:0]                     busy_o,
  output wire [TPBS*6-1:0]                   issue_mask_o,
  output wire [TPBS*6-1:0]                   done_mask_o
);
  wire [TPBS-1:0] tpb_ready;
  wire [TPBS-1:0] tpb_valid;
  wire [TPBS-1:0] csu_valid;
  wire [TPBS-1:0] csu_ready;
  wire [TPBS*INSTR_W-1:0] csu_instr;
  wire [TPBS-1:0] csu_done;
  wire cpu_busy;
  wire accept;

  assign instr_ready_o = &(~destination_i | tpb_ready);
  assign accept = instr_valid_i && instr_ready_o;
  assign tpb_valid = destination_i & {TPBS{accept}};

  shared_service_unit #(.CLIENTS(TPBS), .INSTR_W(INSTR_W)) u_cpu (
    .clk_i(clk_i), .rst_ni(rst_ni),
    .request_valid_i(csu_valid), .request_ready_o(csu_ready),
    .request_instr_i(csu_instr), .done_o(csu_done), .busy_o(cpu_busy)
  );

  generate
    genvar tpb_index;
    for (tpb_index = 0; tpb_index < TPBS; tpb_index = tpb_index + 1) begin : g_tpb
      wire [$clog2(QUEUE_DEPTH+1)-1:0] count_unused;
      wire [COUNTERS*COUNTER_W-1:0] counters_unused;
      tpb_orchestrator #(
        .INSTR_W(INSTR_W), .QUEUE_DEPTH(QUEUE_DEPTH),
        .COUNTERS(COUNTERS), .COUNTER_W(COUNTER_W)
      ) u_tpb (
        .clk_i(clk_i), .rst_ni(rst_ni),
        .instr_valid_i(tpb_valid[tpb_index]),
        .instr_ready_o(tpb_ready[tpb_index]), .instr_i(instr_i),
        .csu_request_valid_o(csu_valid[tpb_index]),
        .csu_request_ready_i(csu_ready[tpb_index]),
        .csu_request_instr_o(csu_instr[tpb_index*INSTR_W +: INSTR_W]),
        .csu_done_i(csu_done[tpb_index]),
        .clear_counter_valid_i(1'b0), .clear_counter_index_i(2'd0),
        .issue_mask_o(issue_mask_o[tpb_index*6 +: 6]),
        .done_mask_o(done_mask_o[tpb_index*6 +: 6]),
        .busy_o(busy_o[tpb_index]), .queue_count_o(count_unused),
        .counters_o(counters_unused)
      );
    end
  endgenerate
endmodule

