module tensor_walker #(
  parameter integer LEVELS = 4,
  parameter integer ADDR_W = 32,
  parameter integer REPEAT_W = 16,
  parameter integer LEVEL_COUNT_W = $clog2(LEVELS + 1)
) (
  input  wire                                  clk_i,
  input  wire                                  rst_ni,
  input  wire                                  start_i,
  output wire                                  ready_o,
  input  wire [LEVEL_COUNT_W-1:0]             level_count_i,
  input  wire [LEVELS*ADDR_W-1:0]             initial_i,
  input  wire [LEVELS*ADDR_W-1:0]             step_i,
  input  wire [LEVELS*ADDR_W-1:0]             final_i,
  input  wire [ADDR_W-1:0]                    base_i,
  input  wire                                  double_buffer_i,
  input  wire [ADDR_W-1:0]                    buffer_offset_i,
  input  wire [REPEAT_W-1:0]                  repeat_count_i,
  output wire                                  address_valid_o,
  input  wire                                  address_ready_i,
  output reg  [ADDR_W-1:0]                    address_o,
  output reg                                   buffer_select_o,
  output reg                                   done_o
);
  reg busy_q;
  reg [LEVEL_COUNT_W-1:0] level_count_q;
  reg [ADDR_W-1:0] initial_q [0:LEVELS-1];
  reg [ADDR_W-1:0] step_q [0:LEVELS-1];
  reg [ADDR_W-1:0] final_q [0:LEVELS-1];
  reg [ADDR_W-1:0] value_q [0:LEVELS-1];
  reg [ADDR_W-1:0] base_q;
  reg [ADDR_W-1:0] buffer_offset_q;
  reg double_buffer_q;
  reg [REPEAT_W-1:0] repeat_count_q;
  reg [REPEAT_W-1:0] repeat_index_q;
  integer level;
  integer inner_level;
  integer advance_level;
  reg found_advance;

  assign ready_o = !busy_q;
  assign address_valid_o = busy_q;

  always @* begin
    address_o = base_q + ((double_buffer_q && buffer_select_o) ? buffer_offset_q : {ADDR_W{1'b0}});
    for (level = 0; level < LEVELS; level = level + 1)
      if (level < level_count_q)
        address_o = address_o + value_q[level];
  end

  always @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      busy_q <= 1'b0;
      done_o <= 1'b0;
      buffer_select_o <= 1'b0;
      level_count_q <= {LEVEL_COUNT_W{1'b0}};
      base_q <= {ADDR_W{1'b0}};
      buffer_offset_q <= {ADDR_W{1'b0}};
      double_buffer_q <= 1'b0;
      repeat_count_q <= {{(REPEAT_W-1){1'b0}}, 1'b1};
      repeat_index_q <= {REPEAT_W{1'b0}};
      for (level = 0; level < LEVELS; level = level + 1) begin
        initial_q[level] <= {ADDR_W{1'b0}};
        step_q[level] <= {ADDR_W{1'b0}};
        final_q[level] <= {ADDR_W{1'b0}};
        value_q[level] <= {ADDR_W{1'b0}};
      end
    end else begin
      done_o <= 1'b0;
      if (start_i && ready_o) begin
        busy_q <= 1'b1;
        level_count_q <= level_count_i;
        base_q <= base_i;
        buffer_offset_q <= buffer_offset_i;
        double_buffer_q <= double_buffer_i;
        repeat_count_q <= (repeat_count_i == {REPEAT_W{1'b0}}) ?
                          {{(REPEAT_W-1){1'b0}}, 1'b1} : repeat_count_i;
        repeat_index_q <= {REPEAT_W{1'b0}};
        buffer_select_o <= 1'b0;
        for (level = 0; level < LEVELS; level = level + 1) begin
          initial_q[level] <= initial_i[level*ADDR_W +: ADDR_W];
          step_q[level] <= step_i[level*ADDR_W +: ADDR_W];
          final_q[level] <= final_i[level*ADDR_W +: ADDR_W];
          value_q[level] <= initial_i[level*ADDR_W +: ADDR_W];
        end
      end else if (address_valid_o && address_ready_i) begin
        found_advance = 1'b0;
        advance_level = -1;
        for (level = LEVELS-1; level >= 0; level = level - 1) begin
          if (!found_advance && (level < level_count_q) && (value_q[level] < final_q[level])) begin
            found_advance = 1'b1;
            advance_level = level;
          end
        end

        if (found_advance) begin
          value_q[advance_level] <= value_q[advance_level] + step_q[advance_level];
          for (inner_level = 0; inner_level < LEVELS; inner_level = inner_level + 1)
            if (inner_level > advance_level)
              value_q[inner_level] <= initial_q[inner_level];
        end else if ((repeat_index_q + 1'b1) < repeat_count_q) begin
          repeat_index_q <= repeat_index_q + 1'b1;
          if (double_buffer_q)
            buffer_select_o <= !buffer_select_o;
          for (level = 0; level < LEVELS; level = level + 1)
            value_q[level] <= initial_q[level];
        end else begin
          busy_q <= 1'b0;
          done_o <= 1'b1;
        end
      end
    end
  end
endmodule

