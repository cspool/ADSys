module mesh_crossbar #(
  parameter integer PORTS = 4,
  parameter integer DATA_W = 256,
  parameter integer DEST_W = $clog2(PORTS)
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire [PORTS-1:0]                     valid_i,
  output reg  [PORTS-1:0]                     ready_o,
  input  wire [PORTS*DEST_W-1:0]              destination_i,
  input  wire [PORTS*DATA_W-1:0]              data_i,
  output reg  [PORTS-1:0]                     valid_o,
  input  wire [PORTS-1:0]                     ready_i,
  output reg  [PORTS*DATA_W-1:0]              data_o
);
  reg [DEST_W-1:0] round_robin_q [0:PORTS-1];
  integer output_port;
  integer offset;
  integer candidate;
  integer selected_input [0:PORTS-1];
  reg [PORTS-1:0] selected_valid;
  reg [DATA_W-1:0] input_data [0:PORTS-1];
  reg [DATA_W-1:0] output_data [0:PORTS-1];

  generate
    genvar data_port;
    for (data_port = 0; data_port < PORTS; data_port = data_port + 1) begin : g_data
      always @* input_data[data_port] = data_i[data_port*DATA_W +: DATA_W];
      always @* data_o[data_port*DATA_W +: DATA_W] = output_data[data_port];
    end
  endgenerate

  always @* begin
    ready_o = {PORTS{1'b0}};
    valid_o = {PORTS{1'b0}};
    selected_valid = {PORTS{1'b0}};
    for (output_port = 0; output_port < PORTS; output_port = output_port + 1) begin
      selected_input[output_port] = 0;
      output_data[output_port] = {DATA_W{1'b0}};
      for (offset = 0; offset < PORTS; offset = offset + 1) begin
        candidate = (round_robin_q[output_port] + offset) % PORTS;
        if (!selected_valid[output_port] && valid_i[candidate] &&
            (destination_i[candidate*DEST_W +: DEST_W] == output_port[DEST_W-1:0])) begin
          selected_valid[output_port] = 1'b1;
          selected_input[output_port] = candidate;
        end
      end
      if (selected_valid[output_port]) begin
        valid_o[output_port] = 1'b1;
        output_data[output_port] = input_data[selected_input[output_port]];
        ready_o[selected_input[output_port]] = ready_i[output_port];
      end
    end
  end

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      for (output_port = 0; output_port < PORTS; output_port = output_port + 1)
        round_robin_q[output_port] <= {DEST_W{1'b0}};
    end else begin
      for (output_port = 0; output_port < PORTS; output_port = output_port + 1) begin
        if (valid_o[output_port] && ready_i[output_port]) begin
          round_robin_q[output_port] <=
            (selected_input[output_port] == PORTS-1) ?
            {DEST_W{1'b0}} : selected_input[output_port] + 1'b1;
        end
      end
    end
  end
endmodule
