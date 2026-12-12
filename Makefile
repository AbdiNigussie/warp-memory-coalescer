VERILATOR ?= verilator
YOSYS ?= yosys
JOBS ?= 3
FLAGS = --cc --exe --build -j $(JOBS) -Wall --trace --top-module coalescer
.PHONY: test bench mutants synth clean wave
test: build1/Vcoalescer build0/Vcoalescer
	@mkdir -p results
	@set -e; for m in 1 0; do ./build$$m/Vcoalescer $$m 2027 20000 >results/test$$m.txt; cat results/test$$m.txt; done
bench: build1/Vcoalescer build0/Vcoalescer
	@mkdir -p results
	./build0/Vcoalescer 0 bench > results/bench0.csv
	./build1/Vcoalescer 1 bench > results/bench1.csv
	python3 compare.py
wave: build1/Vcoalescer
	./build1/Vcoalescer 1 wave
build%/Vcoalescer: coalescer.sv sim.cpp
	$(VERILATOR) $(FLAGS) -GREFILL=$* --Mdir build$* coalescer.sv sim.cpp
mutants: test
	VERILATOR="$(VERILATOR)" python3 mutate.py
synth:
	@mkdir -p results
	@set -e; for m in 0 1; do $(YOSYS) -q -p "read_verilog -sv coalescer.sv; chparam -set REFILL $$m coalescer; synth -top coalescer -noabc; check -assert; tee -o results/cells$$m.json stat -json"; done
clean:
	rm -rf build0 build1 build_p0 build_p1 build_p2
.PHONY: formal
formal:
	@mkdir -p results
	YOSYS="$(YOSYS)" python3 prove.py
.PHONY: protocol area
protocol: build_p0/Vskid build_p1/Vskid build_p2/Vskid
	@mkdir -p results
	@set -e; for m in 0 1 2; do ./build_p$$m/Vskid $$m; done
	python3 verify.py
build_p%/Vskid: skid.sv coalescer.sv protocol.cpp
	$(VERILATOR) --cc --exe --build -j $(JOBS) --trace --top-module skid -GMODE=$* --Mdir build_p$* skid.sv coalescer.sv protocol.cpp
area:
	@mkdir -p results
	@set -e; for m in 0 1 2; do $(YOSYS) -q -p "read_verilog -sv coalescer.sv skid.sv; chparam -set MODE $$m skid; synth -top skid -flatten -noabc; check -assert; tee -o results/area$$m.json stat -json"; done

.PHONY: regression full evidence plots reproduce
regression: test bench wave protocol
full: regression mutants formal synth area
	$(MAKE) plots evidence
evidence:
	python3 tools/audit.py
plots:
	python3 tools/plot.py
.PHONY: fpga
fpga:
	python3 tools/vivado.py
reproduce:
	python3 tools/reproduce.py
