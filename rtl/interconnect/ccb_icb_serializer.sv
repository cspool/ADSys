module ccb_icb_serializer #(
  parameter integer INSTR_W = 256,
  parameter integer FLIT_W = 64,
  parameter integer FLITS = INSTR_W/FLIT_W,
  parameter integer INDEX_W = $clog2(FLITS)
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  instr_valid_i,
  output wire                                  instr_ready_o,
  input  wire [INSTR_W-1:0]                   instr_i,
  output wire                                  flit_valid_o,
  input  wire                                  flit_ready_i,
  output wire [FLIT_W-1:0]                    flit_o,
  output wire                                  flit_last_o,
  output reg                                   done_o
);
  reg busy_q;
  reg [INSTR_W-1:0] instruction_q;
  reg [INDEX_W-1:0] index_q;

  assign instr_ready_o = !busy_q;
  assign flit_valid_o = busy_q;
  assign flit_o = instruction_q[index_q*FLIT_W +: FLIT_W];
  assign flit_last_o = (index_q == FLITS-1);

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      busy_q <= 1'b0;
      instruction_q <= {INSTR_W{1'b0}};
      index_q <= {INDEX_W{1'b0}};
      done_o <= 1'b0;
    end else begin
      done_o <= 1'b0;
      if (instr_valid_i && instr_ready_o) begin
        busy_q <= 1'b1;
        instruction_q <= instr_i;
        index_q <= {INDEX_W{1'b0}};
      end else if (flit_valid_o && flit_ready_i) begin
        if (flit_last_o) begin
          busy_q <= 1'b0;
          index_q <= {INDEX_W{1'b0}};
          done_o <= 1'b1;
        end else begin
          index_q <= index_q + 1'b1;
        end
      end
    end
  end
endmodule

