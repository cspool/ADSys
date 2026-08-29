`include "include/m100_defs.svh"

module m100_cycle_system #(
  parameter integer CLUSTERS = 14,
  parameter integer TPBS_PER_CLUSTER = 4,
  parameter integer TOTAL_TPBS = CLUSTERS*TPBS_PER_CLUSTER,
  parameter integer INSTR_W = `M100_INSTR_W,
  parameter integer ICB_FLIT_W = 64,
  parameter integer QUEUE_DEPTH = 16,
  parameter integer COUNTERS = `M100_COUNTERS,
  parameter integer HBSM_BYTES_PER_TPB = 2*1024*1024,
  parameter integer ENABLE_DATAPATH = 1
) (
  input  wire                                      clk_i,
  input  wire                                      rst_ni,
  input  wire                                      command_valid_i,
  output wire                                      command_ready_o,
  input  wire [INSTR_W-1:0]                       command_i,
  input  wire                                      barrier_start_i,
  input  wire [CLUSTERS-1:0]                      barrier_mask_i,
  output wire                                      barrier_done_o,
  output wire [CLUSTERS-1:0]                      cluster_idle_o,
  output wire [TOTAL_TPBS-1:0]                    tpb_busy_o,
  output wire [TOTAL_TPBS*6-1:0]                  issue_mask_o,
  output wire [TOTAL_TPBS*6-1:0]                  done_mask_o
);
  wire icb_valid;
  wire icb_ready;
  wire [ICB_FLIT_W-1:0] icb_flit;
  wire icb_last;
  wire npu_instr_valid;
  wire npu_instr_ready;
  wire [INSTR_W-1:0] npu_instr;
  wire [TOTAL_TPBS-1:0] destination;

  ccb_control #(
    .INSTR_W(INSTR_W),
    .FLIT_W(ICB_FLIT_W),
    .CLUSTERS(CLUSTERS)
  ) u_ccb (
    .clk_i(clk_i), .rst_ni(rst_ni),
    .instr_valid_i(command_valid_i), .instr_ready_o(command_ready_o),
    .instr_i(command_i), .icb_valid_o(icb_valid), .icb_ready_i(icb_ready),
    .icb_flit_o(icb_flit), .icb_last_o(icb_last),
    .barrier_start_i(barrier_start_i), .barrier_mask_i(barrier_mask_i),
    .cluster_done_i(cluster_idle_o), .barrier_done_o(barrier_done_o)
  );

  icb_receiver #(
    .INSTR_W(INSTR_W), .FLIT_W(ICB_FLIT_W)
  ) u_icb_receiver (
    .clk_i(clk_i), .rst_ni(rst_ni), .flit_valid_i(icb_valid),
    .flit_ready_o(icb_ready), .flit_i(icb_flit), .flit_last_i(icb_last),
    .instr_valid_o(npu_instr_valid), .instr_ready_i(npu_instr_ready),
    .instr_o(npu_instr)
  );

  assign destination = npu_instr[`M100_DEST_LSB +: TOTAL_TPBS];

  m100_npu_top #(
    .CLUSTERS(CLUSTERS), .TPBS_PER_CLUSTER(TPBS_PER_CLUSTER),
    .INSTR_W(INSTR_W), .QUEUE_DEPTH(QUEUE_DEPTH), .COUNTERS(COUNTERS),
    .HBSM_BYTES_PER_TPB(HBSM_BYTES_PER_TPB), .ENABLE_DATAPATH(ENABLE_DATAPATH)
  ) u_npu (
    .clk_i(clk_i), .rst_ni(rst_ni), .instr_valid_i(npu_instr_valid),
    .instr_ready_o(npu_instr_ready), .instr_i(npu_instr),
    .destination_i(destination), .clear_counter_valid_i(1'b0),
    .clear_counter_index_i({$clog2(COUNTERS){1'b0}}),
    .cluster_idle_o(cluster_idle_o), .tpb_busy_o(tpb_busy_o),
    .issue_mask_o(issue_mask_o), .done_mask_o(done_mask_o)
  );
endmodule

