#ifndef VERILOG_MAKER_H
#define VERILOG_MAKER_H
#include <string>
#include <iostream>
#include <vector>
#include "State.h"
#include "SygusExpr.h"
#include "Module.h"
#include "Timer.h"
#include "Ebmc.h"
enum PropertyType{
    
    SAFT_PROPERTY,
    //  Ensures that the system always meets certain safety conditions and does not enter illegal states. 
    //  @(posedge clk) enable |-> (output_signal == expected_value);

    
    LIVENESS_PROPERTY,
    // When a signal is asserted, the system must respond within a specific number of cycles.
    // @(posedge clk) request ##[1:5] acknowledge;
    
    MUTUAL_EXCLUSION_PROPERTY,
    //  Ensures that two signals are never asserted at the same time.
    //  !(signal_A && signal_B);
    
    REACHABILITY_PROPERTY
    //  Ensures that a certain state is reachable from the initial state.
    //  (a == 0 && b == 1)
};

enum BackEndSolver{
    EBMC,
    SBY
};

class VerilogChecker {
    public:
        
        VerilogChecker();
        VerilogChecker(std::string, BackEndSolver);
        VerilogChecker(std::string,std::string,BackEndSolver);
        ~VerilogChecker();
        
        void setVerilogSrcPath(std::string);
        void setformalFilePath(std::string);
        void setTracePath(std::string);

        void addProperty(State*,PropertyType);
        void addProperty(SygusFunction*,PropertyType);
        void cleanProperties();
        
        //The check function will return true if the state is reachable
        bool checkStateReachability(State*);
        smart::helper::EbmcResult checkExprSafety(SygusFunction*, const std::string& tracePath,
                                                  const std::string& scope);
        void setDesignFiles(const std::vector<std::string>& files);
        void setBound(int);
        // Bound for checkStateReachability only; -1 selects k-induction.
        void setReachabilityBound(int);
        void setUnboundCheck(bool);
        void setLegacyEbmcOutput(bool legacy);
        void setTopModule(std::string);
        void setInjectModule(std::string);
        void setClock(std::string);
        void setHomePath(std::string);
        Constrains fixupConstrains(Constrains);
        void setSignals(std::vector<Signal>*);
        void setTimer(Timer*);
    private:
        Timer* timer;
        bool legacyEbmcOutput = false;
        bool unboundCheck;
        int bound;
        int reachabilityBound = 10;
        //BackEndSolver
        BackEndSolver solver;
        

        //parameters of ebmc
        std::string verilogSrcPath;
        std::string homePath;

        
        std::string formalFilePath;
        std::string tracePath;
        std::string topModule;
        // The module the properties are written INTO, which is not always the
        // one EBMC elaborates from. A hierarchical design is checked with
        // --top <design top> while the invariant belongs to whichever module
        // its variables live in. Empty means "same as topModule".
        std::string injectModule;
        std::string clock;

        std::vector<std::string> properties;
        std::vector<PropertyType> propertyTypes;
        // std::vector<std::string> formalFilePaths;
        std::vector<std::string> relatedFilePaths;
        std::vector<Signal>* signals;

        void writeVerilogFile();
        void deleteVerilogFile();
        std::string propertyLabel;
        std::size_t designFileIndex = 0;
        smart::helper::EbmcResult runEBMC(const std::string& trace = {},
                                         const std::string& scope = {});
        bool runSby();

        std::string generateFormalFilePath(PropertyType);
        State* makeReachableState(std::vector<Value*>);
};

#endif