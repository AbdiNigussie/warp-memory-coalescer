// Transaction checker. It tolerates internal latency and never predicts DUT ready.
#include "Vskid.h"
#include "verilated_vcd_c.h"
#include <algorithm>
#include <array>
#include <cstdint>
#include <deque>
#include <fstream>
#include <iostream>
#include <map>
#include <random>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>
using namespace std;
using U=uint32_t;
struct Request { U tag,mask; array<U,32> a; };
struct Beat {
    U base, lanes, words, tag, last;
    bool operator==(const Beat& b) const {
        return tie(base,lanes,words,tag,last)==tie(b.base,b.lanes,b.words,b.tag,b.last);
    }
};
struct Group {
    vector<Beat> list;
    int start, index, population;
    U remaining;
    bool dup;
    string stall;
};
// Build sets of (address -> recipients) first, then sort sectors by smallest lane.
Group partition(const Request& r,int cycle){
    map<U,U> recipients;
    for(int i=0;i<32;++i) if((r.mask>>i)&1) recipients[r.a[i]] |= U(1)<<i;
    map<U,Beat> lines;
    for(auto p:recipients) {
        const U base=p.first-p.first%32;
        auto& b=lines[base]; b.base=base; b.tag=r.tag;
        b.lanes|=p.second; b.words|=1u<<((p.first-base)/4);
    }
    int n=__builtin_popcount(r.mask);
    Group g{{},cycle,0,n,r.mask,int(recipients.size())<n,"none"};
    for(auto p:lines) g.list.push_back(p.second);
    sort(g.list.begin(),g.list.end(),[](Beat a,Beat b){
        return __builtin_ctz(a.lanes)<__builtin_ctz(b.lanes);
    });
    if(!g.list.empty()) g.list.back().last=1;
    return g;
}

Request linear(U tag,U stride=1,U offset=0,U mask=~0u){
    Request r{tag&65535u,mask,{}};
    for(U i=0;i<32;i++) r.a[i]=offset+4*i*stride;
    return r;
}
using Key=tuple<int,int,bool,string>;
map<Key,int> hits;
int bucket(int n){return n<2?n:n<=8?8:n<=16?16:n<=31?31:32;}
struct Stats {
    int cycles=0,accepted=0,sectors=0,blocked=0,backoff=0,simultaneous=0,completed=0;
    long long latency=0;
    int peak=0;
};
struct Harness {
    Vskid d;
    deque<Group> q;
    Beat held{};
    bool stalled=false;
    VerilatedVcdC wave;
    bool tracing=false;
    int tick=0;
    Stats s;
    void clock(bool high){
        d.clk=high; d.eval();
        if(tracing) wave.dump(tick++);
    }
    void check(bool ok,const string& name){
        if(!ok) throw runtime_error("cycle="+to_string(s.cycles)+" field="+name);
    }
    void reset(){
        d.rst=1; d.in_valid=0; d.out_ready=0; clock(0);clock(1);
        q.clear(); stalled=false; d.rst=0; clock(0);
        check(!d.out_valid && d.in_ready,"reset cancel"); s={};
    }
    bool step(const Request* r,bool ready){
        const int c=s.cycles;
        check(c<500000,"timeout");
        d.in_valid=r!=nullptr;
        if(r){
            d.in_tag=r->tag; d.in_mask=r->mask;
            for(int i=0;i<32;i++) d.in_addr[i]=r->a[i];
        }
        d.out_ready=ready;clock(0);
        Beat b{d.out_base,d.out_lanes,d.out_words,d.out_tag,d.out_last};
        if(stalled) check(d.out_valid && b==held,"stall stability");
        stalled=d.out_valid&&!ready; held=b;
        if(d.out_valid){
            check(!q.empty(),"orphan beat");
            Group& g=q.front(); auto expected=g.list.at(g.index);
            check(b.tag==expected.tag,"order/tag");
            check(b.base==expected.base,"first active lane");
            check(b.lanes && !(b.lanes & ~g.remaining) && b.lanes==expected.lanes,"lane partition");
            check(b.words==expected.words,"unique words");
            check(b.last==expected.last,"last");
            if(!ready){
                s.blocked++;
                if(g.stall=="none")
                    g.stall=g.list.size()==1?"only":g.index==0?"first":b.last?"final":"middle";
            } else {
                s.sectors++; g.remaining&=~b.lanes; g.index++;
                if(b.last){
                    check(!g.remaining,"conservation");
                    hits[{bucket(g.population),int(g.list.size()),g.dup,g.stall}]++;
                    int lat=c-g.start;
                    s.completed++; s.latency+=lat; s.peak=max(s.peak,lat);
                    q.pop_front();
                }
            }
        }
        bool accept=r&&d.in_ready;
        if(accept){
            s.accepted++;
            s.simultaneous+=d.out_valid&&ready&&d.out_last;
            if(r->mask) q.push_back(partition(*r,c));
            else hits[{0,0,false,"none"}]++;
        } else if(r) s.backoff++;
        clock(1);s.cycles++;
        return accept;
    }
    void drain(){
        for(int i=0;i<100 && !q.empty();i++) step(nullptr,true);
        check(q.empty(),"lost request");
        for(int i=0;i<3;i++) step(nullptr,true);
    }
    Stats run(const vector<Request>& v,int sched,U seed=2027){
        reset(); mt19937 timing(seed); size_t i=0;
        while(i<v.size()||!q.empty()){
            bool ready=sched==0 || (sched==1?s.cycles%11<6:timing()%100<63);
            if(step(i<v.size()?&v[i]:nullptr,ready)) i++;
        }
        Stats out=s;drain();return out;
    }
    void stress(int mode){
        Request first=linear(1,0,28), second=linear(2,1,0xfffffffcu,0x80000003), third=linear(3,8);
        for(int cancel=0;cancel<=1;cancel++){
            reset(); check(step(&first,true),"initial");
            bool early=step(&second,false);
            check(early==(mode==2),"skid admission");
            for(int j=0;j<14;j++) check(!step(early?&third:&second,false),"backpressure");
            if(cancel){reset();drain();continue;}
            bool same=step(early?&third:&second,true);
            check(same==(mode==1),"last arbitration");
            if(!early && !same) check(step(&second,true),"wait release");
            while(!step(&third,true)) {}
            drain();
        }
        reset(); step(&first,true);
        auto empty=linear(77,1,0,0);
        if(mode==2) {
            check(step(&empty,false) && step(&empty,false),"empty bypass");
            check(step(&second,true),"simultaneous last");
        }
        drain();
    }
    void cross(ofstream& out) {
        // Construct one witness per feasible bin, without depending on random luck.
        hits.clear(); set<Key> seen;
        for(int n=0;n<=32;n++) for(int k=0;k<=n;k++) for(bool dup:{false,true}){
            if((n==0)!=(k==0) || (dup?n<=k:n>8*k)) continue;
            vector<string> stalls={"none"};
            if(k==1) stalls.push_back("only");
            if(k>=2){stalls.push_back("first");stalls.push_back("final");}
            if(k>=3) stalls.push_back("middle");
            for(auto pos:stalls){
                Key key{bucket(n),k,dup,pos};
                if(!seen.insert(key).second) continue;
                auto r=linear(201,0,0,n?~0u>>(32-n):0);
                for(int i=0;i<n;i++) r.a[i]=32*(i%k)+4*(dup?0:i/k);
                reset();check(step(&r,true),"cross admission");
                for(int i=0;i<k;i++){
                    if((i==0&&(pos=="only"||pos=="first"))||(pos=="middle"&&i==1)||
                       (pos=="final"&&i==k-1)) step(nullptr,false);
                    step(nullptr,true);
                }
                drain();check(hits[key]==1,"missing cross witness");
                out<<bucket(n)<<","<<k<<","<<dup<<","<<pos<<","<<hits[key]<<"\n";
            }
        }
        check(hits.size()==seen.size(),"coverage set");
    }
};
int main(int argc,char** argv) try {
    Verilated::commandArgs(argc,argv);
    if(argc!=2) throw runtime_error("mode required");
    int mode=stoi(argv[1]); string prefix="results/mode"+to_string(mode);
    Verilated::traceEverOn(true);
    Harness h; h.stress(mode);
    ofstream cross(prefix+"_cross.csv"); cross<<"population_upper,sectors,duplicate,first_stall,hits\n";
    h.cross(cross);
    ofstream log(prefix+"_random.csv"); log<<"seed,vectors,sectors,cycles,blocked,simultaneous\n";
    for(U seed:{2027u,2028u,2029u}){
        vector<Request> v;
        mt19937 rng(seed);
        for(int i=0;i<3000;i++){
            auto r=linear(i,rng()%12,U(rng())&~3u,U(rng()));
            if(i%4==1) for(auto& a:r.a) a=(rng()%17)*4;
            if(i%4==2) for(auto& a:r.a) a=U(rng())&~3u;
            if(i%121==0) r.mask=0;
            v.push_back(r);
        }
        auto s=h.run(v,2,seed);
        log<<seed<<","<<s.accepted<<","<<s.sectors<<","<<s.cycles<<","<<s.blocked<<","<<s.simultaneous<<"\n";
    }
    ofstream bench(prefix+"_bench.csv");
    bench<<"mode,pattern,schedule,accepted,sectors,cycles,blocked_out,blocked_in,last_accept,warps_per_cycle,mean_latency,max_latency\n";
    for(string pattern:{"broadcast","aligned","scattered","mixed"}) for(int sched=0;sched<3;sched++){
        vector<Request> v;
        for(int i=0;i<1024;i++) v.push_back(linear(i,pattern=="aligned"?1:pattern=="broadcast"?0:
                    pattern=="scattered"?8:(i%5==0?8:i%3),pattern=="mixed"?4:0));
        auto s=h.run(v,sched);
        h.check(s.completed==1024 && s.accepted==1024,"completions");
        if(!sched) h.check(s.cycles==s.sectors+(mode==0?1024:1),"no-stall equation");
        bench<<mode<<","<<pattern<<","<<sched<<","<<s.accepted<<","<<s.sectors<<","<<s.cycles<<","
             <<s.blocked<<","<<s.backoff<<","<<s.simultaneous<<","<<1024./s.cycles<<","
             <<double(s.latency)/s.completed<<","<<s.peak<<"\n";
    }
    if(mode==2){
        h.d.trace(&h.wave,4);h.wave.open("results/skid.vcd");h.tracing=true;
        ifstream replay("replay.txt"); U tag,mask,stride,base;
        vector<Request> v;
        while(replay>>hex>>tag>>mask>>stride>>base) v.push_back(linear(tag,stride,base,mask));
        h.check(v.size()==5,"replay format");h.run(v,1);h.wave.close();
    }
    cout<<"PASS protocol mode="<<mode<<"\n";
} catch(const exception& e){cerr<<"FAIL "<<e.what()<<"\n";return 1;}
