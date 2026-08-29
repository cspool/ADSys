`include "include/m100_defs.svh"

module m100_npu_top #(
  parameter integer CLUSTERS = 14,
  parameter integer TPBS_PER_CLUSTER = 4,
  parameter integer TOTAL_TPBS = CLUSTERS*TPBS_PER_CLUSTER,
  parameter integer INSTR_W = `M100_INSTR_W,
  parameter integer QUEUE_DEPTH = 16,
  parameter integer COUNTERS = `M100_COUNTERS,
`ifdef ADSYS_SYNTH_SMALL
  parameter integer HBSM_BYTES_PER_TPB = 4096,
`else
  parameter integer HBSM_BYTES_PER_TPB = 2*1024*1024,
`endif
  parameter integer ENABLE_DATAPATH = 1
) (
  input  wire                                      clk_i,
  input  wire                                      rst_ni,
  input  wire                                      instr_valid_i,
  output wire                                      instr_ready_o,
  input  wire [INSTR_W-1:0]                       instr_i,
  input  wire [TOTAL_TPBS-1:0]                    destination_i,
  input  wire                                      clear_counter_valid_i,
  input  wire [$clog2(COUNTERS)-1:0]              clear_counter_index_i,
  output wire [CLUSTERS-1:0]                      cluster_idle_o,
  output wire [TOTAL_TPBS-1:0]                    tpb_busy_o,
  output wire [TOTAL_TPBS*6-1:0]                  issue_mask_o,
  output wire [TOTAL_TPBS*6-1:0]                  done_mask_o
);
  wire [CLUSTERS-1:0] cluster_selected;
  wire [CLUSTERS-1:0] cluster_ready;
  wire [CLUSTERS-1:0] cluster_valid;
  wire global_accept;

  generate
    genvar selected_cluster;
    for (selected_cluster = 0; selected_cluster < CLUSTERS; selected_cluster = selected_cluster + 1) begin : g_select
      assign cluster_selected[selected_cluster] =
        |destination_i[selected_cluster*TPBS_PER_CLUSTER +: TPBS_PER_CLUSTER];
    end
  endgenerate

  assign instr_ready_o = &(~cluster_selected | cluster_ready);
  assign global_accept = instr_valid_i && instr_ready_o;
  assign cluster_valid = cluster_selected & {CLUSTERS{global_accept}};

  generate
    genvar cluster_index;
    for (cluster_index = 0; cluster_index < CLUSTERS; cluster_index = cluster_index + 1) begin : g_cluster
      tpb_cluster #(
        .TPBS(TPBS_PER_CLUSTER),
        .INSTR_W(INSTR_W),
        .QUEUE_DEPTH(QUEUE_DEPTH),
        .COUNTERS(COUNTERS),
        .HBSM_BYTES_PER_TPB(HBSM_BYTES_PER_TPB),
        .ENABLE_DATAPATH(ENABLE_DATAPATH)
      ) u_cluster (
        .clk_i(clk_i),
        .rst_ni(rst_ni),
        .instr_valid_i(cluster_valid[cluster_index]),
        .instr_ready_o(cluster_ready[cluster_index]),
        .instr_i(instr_i),
        .destination_i(
          destination_i[cluster_index*TPBS_PER_CLUSTER +: TPBS_PER_CLUSTER]
        ),
        .clear_counter_valid_i(clear_counter_valid_i),
        .clear_counter_index_i(clear_counter_index_i),
        .tpb_busy_o(tpb_busy_o[cluster_index*TPBS_PER_CLUSTER +: TPBS_PER_CLUSTER]),
        .issue_mask_o(
          issue_mask_o[cluster_index*TPBS_PER_CLUSTER*6 +: TPBS_PER_CLUSTER*6]
        ),
        .done_mask_o(
          done_mask_o[cluster_index*TPBS_PER_CLUSTER*6 +: TPBS_PER_CLUSTER*6]
        ),
        .cluster_idle_o(cluster_idle_o[cluster_index])
      );
    end
  endgenerate
endmodule
