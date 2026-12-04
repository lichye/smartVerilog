module leaf(input sig);
  candidate: assert property (!sig);
  unrelated: assert property (sig);
endmodule
module wrapper #(parameter V = 0)();
  leaf u(.sig(V != 0));
endmodule
module scope_probe;
  wrapper #(.V(0)) narrow();
  wrapper #(.V(1)) wide();
endmodule
