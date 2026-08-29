module drb_broadcast #(
  parameter integer TARGETS = 4,
  parameter integer DATA_W = 256
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  valid_i,
  output wire                                  ready_o,
  input  wire [TARGETS-1:0]                   destination_i,
  input  wire [DATA_W-1:0]                    data_i,
  output wire [TARGETS-1:0]                   valid_o,
  input  wire [TARGETS-1:0]                   ready_i,
  output wire [TARGETS*DATA_W-1:0]            data_o
);
  reg holding_q;
  reg [TARGETS-1:0] pending_q;
  reg [DATA_W-1:0] data_q;
  integer target;

  assign ready_o = !holding_q;
  assign valid_o = pending_q;
  generate
    genvar target_index;
    for (target_index = 0; target_index < TARGETS; target_index = target_index + 1) begin : g_data
      assign data_o[target_index*DATA_W +: DATA_W] = data_q;
    end
  endgenerate

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      holding_q <= 1'b0;
      pending_q <= {TARGETS{1'b0}};
      data_q <= {DATA_W{1'b0}};
    end else begin
      if (holding_q) begin
        for (target = 0; target < TARGETS; target = target + 1)
          if (pending_q[target] && ready_i[target])
            pending_q[target] <= 1'b0;
        if ((pending_q & ~ready_i) == {TARGETS{1'b0}})
          holding_q <= 1'b0;
      end else if (valid_i) begin
        data_q <= data_i;
        pending_q <= destination_i;
        holding_q <= (destination_i != {TARGETS{1'b0}});
      end
    end
  end
endmodule

