// MODE 0 = wait, 1 = refill, 2 = refill + fall-through input buffer.
module skid #(parameter integer MODE=2) (
    input logic clk, rst, in_valid, out_ready,
    input logic [15:0] in_tag,
    input logic [31:0] in_mask,
    input logic [1023:0] in_addr,
    output logic in_ready, out_valid, out_last,
    output logic [15:0] out_tag,
    output logic [31:0] out_base, out_lanes,
    output logic [7:0] out_words
);
    logic full, take;
    logic [15:0] tag;
    logic [31:0] mask;
    logic [1023:0] addr;
    // Only the register full drives upstream ready in MODE 2.
    assign in_ready = MODE == 2 ? !full : take;
    always_ff @(posedge clk) begin
        if (rst || MODE != 2) full <= 0;
        else if (full) begin
            if (take) full <= 0;
        end else if (in_valid && !take && |in_mask) begin
            full <= 1;
            tag <= in_tag;
            mask <= in_mask;
            addr <= in_addr;
        end
    end
    coalescer #(.REFILL(MODE != 0)) core (
        .clk, .rst, .in_valid(full || in_valid), .in_ready(take),
        .in_tag(full ? tag : in_tag), .in_mask(full ? mask : in_mask),
        .in_addr(full ? addr : in_addr),
        .out_ready, .out_valid, .out_last, .out_tag, .out_base, .out_lanes, .out_words
    );
endmodule
