module icb_receiver #(
  parameter integer INSTR_W = 256,
  parameter integer FLIT_W = 64,
  parameter integer FLITS = INSTR_W/FLIT_W,
  parameter integer INDEX_W = $clog2(FLITS)
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  flit_valid_i,
  output wire                                  flit_ready_o,
  input  wire [FLIT_W-1:0]                    flit_i,
  input  wire                                  flit_last_i,
  output reg                                   instr_valid_o,
  input  wire                                  instr_ready_i,
  output reg  [INSTR_W-1:0]                   instr_o
);
  reg [INSTR_W-1:0] assembly_q;
  reg [INDEX_W-1:0] index_q;

  assign flit_ready_o = !instr_valid_o || instr_ready_i;

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      assembly_q <= {INSTR_W{1'b0}};
      index_q <= {INDEX_W{1'b0}};
      instr_valid_o <= 1'b0;
      instr_o <= {INSTR_W{1'b0}};
    end else begin
      if (instr_valid_o && instr_ready_i)
        instr_valid_o <= 1'b0;
      if (flit_valid_i && flit_ready_o) begin
        assembly_q[index_q*FLIT_W +: FLIT_W] <= flit_i;
        if (flit_last_i || (index_q == FLITS-1)) begin
          instr_o <= assembly_q;
          instr_o[index_q*FLIT_W +: FLIT_W] <= flit_i;
          instr_valid_o <= 1'b1;
          index_q <= {INDEX_W{1'b0}};
        end else begin
          index_q <= index_q + 1'b1;
        end
      end
    end
  end
endmodule

