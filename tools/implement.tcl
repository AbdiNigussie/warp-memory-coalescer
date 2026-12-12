# Out-of-context timing, no package I/O. Run from the repository root.
set_param general.maxThreads 4
lassign $argv design size banks part period placement
set prefix build/${design}_${size}_${banks}
if {$placement eq "Quick"} {append prefix "_quick"}
file mkdir build
if {$design eq "skid"} {
    read_verilog -sv [list coalescer.sv skid.sv]
    set generics [list MODE=$size]
} else {error "unknown design"}
set xdc [open $prefix.xdc w]
puts $xdc "create_clock -name core -period $period \[get_ports clk\]"
close $xdc
read_xdc $prefix.xdc
synth_design -mode out_of_context -top $design -generic $generics -part $part -flatten_hierarchy rebuilt
opt_design
if {$placement eq "Quick"} {
    place_design -directive Quick
} else {
    place_design
}
route_design
report_utilization -file $prefix.util.rpt
report_timing_summary -file $prefix.time.rpt
report_route_status -file $prefix.route.rpt
set reg [all_registers]
set maxpath [get_timing_paths -from $reg -to $reg -delay_type max -max_paths 1]
set minpath [get_timing_paths -from $reg -to $reg -delay_type min -max_paths 1]
if {[llength $maxpath] == 0 || [llength $minpath] == 0} {error "missing timed paths"}
set f [open $prefix.csv w]
puts $f "tool,part,stage,top,parameter,banks,ns,setup_slack_ns,hold_slack_ns,lut_sites,ff,bram_tiles,dsp"
set u [report_utilization -return_string]
set metrics {}
foreach row {{Slice LUTs} {Register as Flip Flop} {Block RAM Tile} {DSPs}} {
    set pattern [format {\|\s*%s\*?\s*\|\s*([0-9.]+)} $row]
    if {![regexp $pattern $u -> n]} {error "missing utilization $row"}
    lappend metrics $n
}
puts $f "[version -short],$part,route_design,$design,$size,$banks,$period,[get_property SLACK $maxpath],[get_property SLACK $minpath],[join $metrics ,]"
close $f
exit
