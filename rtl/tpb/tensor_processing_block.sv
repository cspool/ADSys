`include "include/m100_defs.svh"

module tensor_processing_block #(
  parameter integer INSTR_W = `M100_INSTR_W,
  parameter integer QUEUE_DEPTH = 16,
  parameter integer COUNTERS = `M100_COUNTERS,
  parameter integer COUNTER_W = `M100_COUNTER_W,
`ifdef ADSYS_SYNTH_SMALL
  parameter integer HBSM_BYTES = 4096,
`else
  parameter integer HBSM_BYTES = 2*1024*1024,
`endif
  parameter integer HBSM_BANKS = 32,
  parameter integer HBSM_REQUESTERS = 8,
  parameter integer HBSM_DATA_W = 256,
  parameter integer ADDR_W = 32,
  parameter integer TWU_LEVELS = 4,
  parameter integer ENABLE_DATAPATH = 1
) (
  input  wire                                          clk_i,
  input  wire                                          rst_ni,
  input  wire                                          instr_valid_i,
  output wire                                          instr_ready_o,
  input  wire [INSTR_W-1:0]                           instr_i,
  output wire                                          csu_request_valid_o,
  input  wire                                          csu_request_ready_i,
  output wire [INSTR_W-1:0]                           csu_request_instr_o,
  input  wire                                          csu_done_i,
  input  wire                                          clear_counter_valid_i,
  input  wire [$clog2(COUNTERS)-1:0]                  clear_counter_index_i,
  output wire [5:0]                                    issue_mask_o,
  output wire [5:0]                                    done_mask_o,
  output wire                                          busy_o,
  output wire [$clog2(QUEUE_DEPTH+1)-1:0]              queue_count_o,
  output wire [COUNTERS*COUNTER_W-1:0]                counters_o,
  input  wire [HBSM_REQUESTERS-1:0]                   hbsm_req_valid_i,
  input  wire [HBSM_REQUESTERS-1:0]                   hbsm_req_write_i,
  input  wire [HBSM_REQUESTERS*ADDR_W-1:0]            hbsm_req_addr_i,
  input  wire [HBSM_REQUESTERS*HBSM_DATA_W-1:0]       hbsm_req_wdata_i,
  input  wire [HBSM_REQUESTERS*(HBSM_DATA_W/8)-1:0]   hbsm_req_wstrb_i,
  output wire [HBSM_REQUESTERS-1:0]                   hbsm_req_ready_o,
  output wire [HBSM_REQUESTERS-1:0]                   hbsm_rsp_valid_o,
  input  wire [HBSM_REQUESTERS-1:0]                   hbsm_rsp_ready_i,
  output wire [HBSM_REQUESTERS*HBSM_DATA_W-1:0]       hbsm_rsp_rdata_o,
  input  wire                                          twu_start_i,
  output wire                                          twu_ready_o,
  input  wire [$clog2(TWU_LEVELS+1)-1:0]              twu_level_count_i,
  input  wire [TWU_LEVELS*ADDR_W-1:0]                 twu_initial_i,
  input  wire [TWU_LEVELS*ADDR_W-1:0]                 twu_step_i,
  input  wire [TWU_LEVELS*ADDR_W-1:0]                 twu_final_i,
  input  wire [ADDR_W-1:0]                            twu_base_i,
  input  wire                                          twu_double_buffer_i,
  input  wire [ADDR_W-1:0]                            twu_buffer_offset_i,
  input  wire [15:0]                                   twu_repeat_count_i,
  output wire                                          twu_address_valid_o,
  input  wire                                          twu_address_ready_i,
  output wire [ADDR_W-1:0]                            twu_address_o,
  output wire                                          twu_buffer_select_o,
  output wire                                          twu_done_o
);
  tpb_orchestrator #(
    .INSTR_W(INSTR_W),
    .QUEUE_DEPTH(QUEUE_DEPTH),
    .COUNTERS(COUNTERS),
    .COUNTER_W(COUNTER_W)
  ) u_orchestrator (
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .instr_valid_i(instr_valid_i),
    .instr_ready_o(instr_ready_o),
    .instr_i(instr_i),
    .csu_request_valid_o(csu_request_valid_o),
    .csu_request_ready_i(csu_request_ready_i),
    .csu_request_instr_o(csu_request_instr_o),
    .csu_done_i(csu_done_i),
    .clear_counter_valid_i(clear_counter_valid_i),
    .clear_counter_index_i(clear_counter_index_i),
    .issue_mask_o(issue_mask_o),
    .done_mask_o(done_mask_o),
    .busy_o(busy_o),
    .queue_count_o(queue_count_o),
    .counters_o(counters_o)
  );

  generate
    if (ENABLE_DATAPATH) begin : g_datapath
      banked_hbsm #(
        .TOTAL_BYTES(HBSM_BYTES),
        .BANKS(HBSM_BANKS),
        .REQUESTERS(HBSM_REQUESTERS),
        .DATA_W(HBSM_DATA_W),
        .ADDR_W(ADDR_W)
      ) u_hbsm (
        .clk_i(clk_i),
        .rst_ni(rst_ni),
        .req_valid_i(hbsm_req_valid_i),
        .req_write_i(hbsm_req_write_i),
        .req_addr_i(hbsm_req_addr_i),
        .req_wdata_i(hbsm_req_wdata_i),
        .req_wstrb_i(hbsm_req_wstrb_i),
        .req_ready_o(hbsm_req_ready_o),
        .rsp_valid_o(hbsm_rsp_valid_o),
        .rsp_ready_i(hbsm_rsp_ready_i),
        .rsp_rdata_o(hbsm_rsp_rdata_o)
      );

      tensor_walker #(
        .LEVELS(TWU_LEVELS),
        .ADDR_W(ADDR_W)
      ) u_twu (
        .clk_i(clk_i),
        .rst_ni(rst_ni),
        .start_i(twu_start_i),
        .ready_o(twu_ready_o),
        .level_count_i(twu_level_count_i),
        .initial_i(twu_initial_i),
        .step_i(twu_step_i),
        .final_i(twu_final_i),
        .base_i(twu_base_i),
        .double_buffer_i(twu_double_buffer_i),
        .buffer_offset_i(twu_buffer_offset_i),
        .repeat_count_i(twu_repeat_count_i),
        .address_valid_o(twu_address_valid_o),
        .address_ready_i(twu_address_ready_i),
        .address_o(twu_address_o),
        .buffer_select_o(twu_buffer_select_o),
        .done_o(twu_done_o)
      );
    end else begin : g_no_datapath
      assign hbsm_req_ready_o = {HBSM_REQUESTERS{1'b0}};
      assign hbsm_rsp_valid_o = {HBSM_REQUESTERS{1'b0}};
      assign hbsm_rsp_rdata_o = {(HBSM_REQUESTERS*HBSM_DATA_W){1'b0}};
      assign twu_ready_o = 1'b1;
      assign twu_address_valid_o = 1'b0;
      assign twu_address_o = {ADDR_W{1'b0}};
      assign twu_buffer_select_o = 1'b0;
      assign twu_done_o = 1'b0;
    end
  endgenerate
endmodule
