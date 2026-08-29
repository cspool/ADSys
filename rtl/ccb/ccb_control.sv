module ccb_control #(
  parameter integer INSTR_W = 256,
  parameter integer FLIT_W = 64,
  parameter integer CLUSTERS = 14
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  instr_valid_i,
  output wire                                  instr_ready_o,
  input  wire [INSTR_W-1:0]                   instr_i,
  output wire                                  icb_valid_o,
  input  wire                                  icb_ready_i,
  output wire [FLIT_W-1:0]                    icb_flit_o,
  output wire                                  icb_last_o,
  input  wire                                  barrier_start_i,
  input  wire [CLUSTERS-1:0]                  barrier_mask_i,
  input  wire [CLUSTERS-1:0]                  cluster_done_i,
  output reg                                   barrier_done_o
);
  reg barrier_active_q;
  reg [CLUSTERS-1:0] barrier_mask_q;
  reg [CLUSTERS-1:0] completed_q;
  wire serializer_done;

  ccb_icb_serializer #(
    .INSTR_W(INSTR_W),
    .FLIT_W(FLIT_W)
  ) u_serializer (
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .instr_valid_i(instr_valid_i),
    .instr_ready_o(instr_ready_o),
    .instr_i(instr_i),
    .flit_valid_o(icb_valid_o),
    .flit_ready_i(icb_ready_i),
    .flit_o(icb_flit_o),
    .flit_last_o(icb_last_o),
    .done_o(serializer_done)
  );

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      barrier_active_q <= 1'b0;
      barrier_mask_q <= {CLUSTERS{1'b0}};
      completed_q <= {CLUSTERS{1'b0}};
      barrier_done_o <= 1'b0;
    end else begin
      barrier_done_o <= 1'b0;
      if (barrier_start_i) begin
        barrier_active_q <= 1'b1;
        barrier_mask_q <= barrier_mask_i;
        completed_q <= cluster_done_i;
      end else if (barrier_active_q) begin
        completed_q <= completed_q | cluster_done_i;
        if (((completed_q | cluster_done_i) & barrier_mask_q) == barrier_mask_q) begin
          barrier_active_q <= 1'b0;
          barrier_done_o <= 1'b1;
        end
      end
    end
  end
endmodule

