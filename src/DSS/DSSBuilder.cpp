//
// Created by chiheb on 13/07/22.
//

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <map>
#include <set>
#include <random>
#include <sstream>
#include <memory>
#include "DSS/DSSBuilder.h"
#include "DSS/ArcSync.h"
#include <fstream>
#include <algorithm>

// Enable/disable reduction on the fly
//#define REDUCTION

namespace {
// Hash of a pair (start product, destination name), consistent with the equality of the products
struct ProductPairHash {
    size_t operator()(const std::pair<ProductSCC, ProductSCC> &pair) const {
        return (pair.first.hash() ^ 0x9e3779b97f4a7c15ULL) * 1099511628211ULL ^ pair.second.hash();
    }
};
}

DSSBuilder::DSSBuilder(ModularPetriNet *ptr, const bool reduction) : m_petri(ptr), m_reduction(reduction) {
    for (size_t i{}; i < ModularPetriNet::getModuleCount(); ++i) {
        m_dss.addModule(new ModuleSS(i));
    }
    m_tau.setName("tau");
}

TransitionFusionSet *DSSBuilder::arcLabel(TransitionFusionSet *fusion, const int module) {
    return fusion->participate(module) ? fusion : &m_tau;
}

/*
 * @brief Free the metastates merged by the reduction. Their markings and SCCs, to which names and source products
 *        refer, are in local graphs that are kept (see PetriNet::getLocalGraph())
 * @param built the metastates of each module before the reduction
 */
void DSSBuilder::freeUnusedMetaStates(const vector<vector<MetaState *>> &built) {
    for (size_t module {}; module < ModularPetriNet::getModuleCount(); ++module) {
        for (const auto ms: built[module]) {
            if (!m_dss[module]->contains(ms)) delete ms;
        }
    }
}

/*
 * @brief Build the DSS
 */
void DSSBuilder::build() {
    buildInitialMS();
}

/*
 * @brief Build initial MS
 */
void DSSBuilder::buildInitialMS() {
    MetaState *ms;
    // Build initial meta-states
    auto productscc{new ProductSCC()};
    vector<MetaState *> list_metastates;
    for (int module {}; module < ModularPetriNet::getModuleCount(); ++module) {
        ms = m_petri->getModule(module)->getMetaState(m_petri->getModule(module)->getMarking());
        m_dss[module]->insertMS(ms);
        list_metastates.push_back(ms);
        productscc->addSCC(ms->getInitialSCC());
    }
    // Setting name for meta-states
    for (const auto lm: list_metastates)
        lm->setProductSCCName(productscc);
    // Initial state of each module (its initial metastate may be merged into another one by the reduction)
    for (size_t module {}; module < list_metastates.size(); ++module) {
        m_dss[module]->setInitialState(productscc, *list_metastates[module]->getListMarkings()[0]);
    }

    // Depth-first search on the products of metastates. A frame is expanded (its enabled fusions are fired) when
    // it reaches the top of the stack, and stays there until all the frames pushed after it are done: then all the
    // metastates reachable from it have been built, and those that can be merged have been (post-order), so that
    // its metastates can be merged on the fly with equivalent ones.
    // The sync-closure of the metastates of a frame only needs their arcs and the SCCs of the metastates of the frame:
    // it is computed right after the expansion, and the source products are then freed (arcs compacted), instead of
    // staying on the stack until post-order. On tring10 cfg1, closing and merging only in post-order keeps the memory
    // 2-2.5x lower than a breadth-first search, which closes a metastate before its successors are built.
    // The enabled fusions (and the products of markings enabling them) are only computed when a frame is
    // expanded, and freed once fired: the stack does not keep them for all the pending products
    struct Frame {
        vector<MetaState *> metastates;
        bool expanded {false};
    };
    vector<RElement_dss> list_fusions;
    vector<Frame> stack_frames;
    stack_frames.push_back({std::move(list_metastates)});

    while (!stack_frames.empty()) {
        if (stack_frames.back().expanded) {
            // Post-order: the metastates reachable from the frame are closed, and merged when they could be, so
            // that the metastates of the frame can be merged on the fly with equivalent ones (their sync-closure has
            // been computed when the frame was expanded). Their arcs are compacted again, since their destinations
            // may have been merged since
            const auto &metastates {stack_frames.back().metastates};
            for (const auto ms: metastates) {
                ms->compactSyncArcs();
                ms->setClosed();
            }
            if (m_reduction) {
                for (size_t module {}; module < metastates.size(); ++module) {
                    m_dss[module]->mergeIfEquivalent(metastates[module]);
                }
                // The metastates of the frame may be destroyed: the frame is popped right after
                for (size_t module {}; module < metastates.size(); ++module) {
                    m_dss[module]->reduceDuringConstruction();
                }
            }
            stack_frames.pop_back();
            continue;
        }
        stack_frames.back().expanded = true;
        vector<MetaState *> source_metastates {stack_frames.back().metastates}; // copy: the stack may grow
        list_fusions.clear();
        m_petri->extractEnabledFusionReduced(source_metastates, list_fusions);
        for (const auto &elt: list_fusions) {
            // (start product, destination name) of the global states already fired for this fusion: another global
            // state giving the same pair would add the same arcs (same label, same start product, same destination)
            std::unordered_set<std::pair<ProductSCC, ProductSCC>, ProductPairHash> fired;
            for (int index_global_state {}; index_global_state < elt.m_gs->size(); index_global_state++) {
                vector<Marking *> *global_state = elt.m_gs->at(index_global_state);
                TransitionFusionSet *fusion = elt.m_fusion;

                for (int module = 0; module < ModularPetriNet::getModuleCount(); ++module) {
                    if (fusion->participate(module)) {
                        m_petri->getModule(module)->setMarking((*global_state)[module]);
                    }
                    else {
                        Marking *marking = elt.getMetaState(module)->getInitialSCC()->getListStates()->at(0);
                        m_petri->getModule(module)->setMarking(marking);
                    }

                }

                fusion->fire();

                // Name of the destination metastates: product of the initial SCCs of the reached markings.
                // The SCC of a reached marking is found in a metastate already built that contains it. Otherwise,
                // the metastate reached from the marking is computed: the destination metastate of this module
                // is then necessarily new (no metastate of the module has this initial SCC), and it is this one
                //cout << "Build destination meta-states" << endl;
                auto *dest_productscc = new ProductSCC();
                vector<Marking> reached_markings;
                reached_markings.reserve(ModularPetriNet::getModuleCount());
                vector<MetaState *> computed(ModularPetriNet::getModuleCount(), nullptr);
                for (int module = 0; module < ModularPetriNet::getModuleCount(); ++module) {
                    reached_markings.push_back(m_petri->getModule(module)->getMarking());
#ifdef REDUCTION
                    if (fusion->participate(module)) {
#endif

                    SCC *dest_scc {m_petri->getModule(module)->findComputedSCC(reached_markings[module])};
                    if (!dest_scc) {
                        computed[module] = m_petri->getModule(module)->getMetaState(reached_markings[module]);
                        dest_scc = computed[module]->getInitialSCC();
                    }
                    dest_productscc->addSCC(dest_scc);
#ifdef REDUCTION
                    } else dest_productscc->addSCC(elt.getMetaState(module)->getProductSCCName()->getSCC(module));
#endif
                }

                // Compute the start product
                ProductSCC startProduct;
                for (int i{}; i < global_state->size(); ++i) {
                    MetaState *_source_ms = elt.getMetaState(i);
                    if (fusion->participate(i)) {
                        SCC *_scc = _source_ms->findSCC((*global_state)[i]);
                        startProduct.addSCC(_scc);
                    }
                    else {
                        // Module i is not synchronised on fusion: any SCC of its metastate
                        startProduct.addSCC(dest_productscc->getSCC(i), true);
                    }
                }
                if (!fired.emplace(startProduct, *dest_productscc).second) {
                    // Its destination metastates have been found or built for the first one: nothing was computed
                    delete dest_productscc;
                    for (int module {}; module < ModularPetriNet::getModuleCount(); ++module) {
                        delete computed[module]; // Its local graph is kept
                    }
                    continue;
                }
                // Check whether the computed product SCC exists or not
                vector<MetaState *> list_dest_metastates;
                bool exist = false;
                bool named = false; // dest_productscc has been given to a metastate as its name
                for (int module{}; module < ModularPetriNet::getModuleCount(); ++module) {
                    if (!m_dss[module]->findMetaStateByProductSCC(*dest_productscc)) {
                        // New destination metastate: computed from the reached marking
                        // Several metastates may have the same markings and different names: a metastate already
                        // containing the reached marking does not prevent computing a new one
                        MetaState *dest_ms {computed[module] ? std::exchange(computed[module], nullptr)
                                                             : m_petri->getModule(module)->getMetaState(reached_markings[module])};
                        elt.getMetaState(module)->addSyncArc(startProduct, arcLabel(fusion, module), dest_ms);
                        m_dss[module]->insertMS(dest_ms);
                        dest_ms->setProductSCCName(dest_productscc);
                        named = true;
                        list_dest_metastates.push_back(dest_ms);
                    } else {
                        exist = true;
                        MetaState *ms_dest = m_dss[module]->findMetaStateByProductSCC(*dest_productscc);
                        elt.getMetaState(module)->addSyncArc(startProduct, arcLabel(fusion, module), ms_dest);
                        list_dest_metastates.push_back(ms_dest);
                    }
                }
                // Otherwise, the name only served to look the destination metastates up
                if (!named) delete dest_productscc;
                // Not expected (see above); its local graph is kept
                for (int module {}; module < ModularPetriNet::getModuleCount(); ++module) {
                    delete computed[module]; // Its local graph is kept
                }

                if (!exist) stack_frames.push_back({std::move(list_dest_metastates)});
            }
        }
        for (const auto &elt: list_fusions) ModularPetriNet::freeGlobalStates(elt.m_gs);
        // The arcs of the metastates of the frame are complete: their sync-closure only needs them and the SCCs of the
        // metastates of the frame, so it is computed now, and the source products freed (arcs compacted)
        for (size_t module {}; module < source_metastates.size(); ++module) {
            m_dss[module]->computeSyncClosedSCC(source_metastates[module]);
        }
        for (const auto ms: source_metastates) ms->compactSyncArcs();
    }
    // Metastates built (including the ones merged and destroyed during the construction), and the ones still alive,
    // before the final reduction merges some of them
    vector<vector<MetaState *>> built(ModularPetriNet::getModuleCount());
    for (size_t module {}; module < ModularPetriNet::getModuleCount(); ++module) {
        built[module] = m_dss[module]->getListMetaStates();
        m_built_metastates += m_dss[module]->getInsertedCount();
    }
    // End of the on the fly reduction, then reduction of the metastates by bisimulation (coarsest equivalence)
    for (size_t module {}; module < ModularPetriNet::getModuleCount(); ++module) m_dss[module]->finishMerges();
    if (m_reduction) {
        size_t before {}, removed {};
        for (size_t module {}; module < ModularPetriNet::getModuleCount(); ++module) {
            before += m_dss[module]->getMetaStateCount();
            removed += m_dss[module]->reduceByBisimulation();
        }
    }
    // The redirection of the arcs by finishMerges() and reduceByBisimulation() may make arcs of a metastate equal
    for (size_t module {}; module < ModularPetriNet::getModuleCount(); ++module) {
        for (const auto ms: m_dss[module]->getListMetaStates()) ms->compactSyncArcs();
    }
    freeUnusedMetaStates(built);
    // SCCs where a module may stay forever because another module can loop forever
    for (size_t module{};module<ModularPetriNet::getModuleCount();++module) {
        for (auto ms: m_dss[module]->getListMetaStates()) {
            m_dss[module]->markOthersCanLoop(ms);
        }
    }
}


void DSSBuilder::writeToFile(const string &filename) {
    std::ofstream myfile;
    myfile.open(filename);
    writeDot(myfile, nullptr);
    myfile.close();
}

void DSSBuilder::writeDot(std::ostream &myfile, vector<SyncLoop> *loops) {
    // In layout mode, the helper nodes of the reflexive sync arcs are invisible: they only reserve room
    const string hidden {loops ? ",style=invis" : ""};
    myfile << "digraph " << "fichier " << "{" << endl;
    myfile << "compound=true" << endl;
    for (int module{}; module < ModularPetriNet::getModuleCount(); ++module) {
        PetriNet *petri = m_petri->getModule(module);
        for (int i {}; i < m_dss[module]->getMetaStateCount(); i++) {
            MetaState *ms = m_dss[module]->getMetaState(i);
            ProductSCC *pscc = ms->getProductSCCName();

            myfile << "subgraph cluster" << getProductSCCName(pscc) << module
                   << " {" << endl;
            /*********************************/

            // One nested cluster per SCC, containing the markings of the SCC
            for (const auto &scc: *ms->getListSCCs()) {
                const auto sccName {petri->getSCCName(scc)};
                myfile << "subgraph " << getSCCClusterName(scc, pscc, module) << " {" << endl;
                for (const auto &marking: *scc->getListStates()) {
                    auto markingName = petri->getMarkingName(*marking);
                    myfile << markingName << getProductSCCName(pscc);
                    myfile << " [label=\"" << markingName << "\"] ";
                    myfile << ";\n";
                }
                myfile << "label=\"" << sccName << "\"" << endl;
                // A sync-closed SCC is drawn in bold green
                if (ms->isSyncClosed(scc)) myfile << "style=\"dashed,bold\";color=green;fontcolor=green" << endl;
                else myfile << "style=dashed;color=black;fontcolor=black" << endl;
                myfile << "}" << endl;
            }

            for (const auto &source: ms->getListMarkings()) {
                auto sourceName = petri->getMarkingName(*source);
                const auto &lsucc = source->getListSucc();
                if (!lsucc.empty()) {
                    for (const auto &elt: lsucc) {
                        myfile << sourceName << getProductSCCName(pscc);
                        string tName = elt.first->getName();
                        myfile << " -> ";
                        auto destName = petri->getMarkingName(*elt.second);
                        myfile << destName << getProductSCCName(pscc);
                        myfile << "[label=\"" << tName << "\"]" << " ;" << endl;
                    }
                }
            }

            myfile << "label=\"" << getProductSCCName(pscc) << module << "\"" << endl;
            myfile << "style=solid" << endl;
            myfile << "}" << endl;

            // A sync arc links a metastate to another one (ltail/lhead are the metastate clusters)
            const string sourceCluster {"cluster" + getProductSCCName(pscc) + std::to_string(module)};
            // A sync arc is attached to a marking node of each metastate: the representative marking of the SCC of its name
            const auto anchorNode = [&](MetaState *metastate) {
                const auto name {metastate->getProductSCCName()};
                return petri->getMarkingName(*name->getSCC(module)->getListStates()->at(0)) + getProductSCCName(name);
            };
            const string sourceNode {anchorNode(ms)};
            size_t loop_count {};
            for (const auto &arc: ms->getSyncSucc()) { // Build output edges of Metastate ms
                MetaState *ms_dest = arc.getDestination();
                const string destCluster {"cluster" + getProductSCCName(ms_dest->getProductSCCName()) + std::to_string(module)};
                const string label {"(" + getSourceProductName(ms, arc, module) + "," + arc.getFusion()->getName() + ")"};
                if (destCluster == sourceCluster) {
                    // Graphviz cannot draw an edge from a cluster to itself: the loop goes through
                    // a helper node outside the metastate, which carries the label.
                    // renderToFile() hides it and draws the loop itself, with explicit coordinates.
                    const string loopNode {"loop_" + sourceCluster + "_" + std::to_string(loop_count++)};
                    myfile << loopNode << " [shape=plaintext,fontcolor=red,width=0,height=0,margin=0.05,label=\"" << label << "\"" << hidden << "]" << endl;
                    myfile << sourceNode << " -> " << loopNode << " [ltail=" << sourceCluster << ",color=red,arrowhead=none" << hidden << "]" << endl;
                    myfile << sourceNode << " -> " << loopNode << " [ltail=" << sourceCluster << ",color=red,dir=back" << hidden << "]" << endl;
                    if (loops) loops->push_back({sourceCluster, label});
                    continue;
                }
                myfile << sourceNode << " -> " << anchorNode(ms_dest);
                myfile << " [lhead=" << destCluster << ",ltail=" << sourceCluster;
                myfile << ",color=red,shape=curve,label=\"" << label << "\"]" << endl;
            }
        }
    }
    myfile << "}" << endl;
}

// Quote a file name for the shell
static string shellQuote(const string &text) {
    string res {"'"};
    for (const char c: text) {
        if (c == '\'') res += "'\\''";
        else res += c;
    }
    return res + "'";
}

/*
 * @brief Render the graph in an image file, in two Graphviz passes:
 *        1. dot computes the layout;
 *        2. each reflexive sync arc, that Graphviz cannot draw on a cluster, is added with explicit coordinates
 *           as a loop from the bottom-left to the bottom-right corner of its metastate, and neato -n2 renders.
 * @param filename image file; its extension gives the format (svg, png, pdf, ...)
 * @return false if Graphviz (dot and neato) is missing or fails
 */
bool DSSBuilder::renderToFile(const string &filename) {
    namespace fs = std::filesystem;
    const double loop_depth {28}, loop_step {26}, arrow {10}, font_size {14}; // in points

    string format {fs::path(filename).extension().string()};
    format = format.empty() ? "svg" : format.substr(1);

    const fs::path dir {fs::temp_directory_path() / ("dss_render_" + std::to_string(std::random_device{}()))};
    fs::create_directories(dir);
    struct Cleaner {
        fs::path dir;
        ~Cleaner() { std::error_code ec; fs::remove_all(dir, ec); }
    } cleaner {dir};
    const string pass1 {(dir / "pass1.dot").string()}, laid {(dir / "laid.dot").string()}, final_dot {(dir / "final.dot").string()};

    // Pass 1: layout
    vector<SyncLoop> loops;
    {
        std::ofstream file(pass1);
        writeDot(file, &loops);
    }
    if (std::system(("dot -Tdot -o " + shellQuote(laid) + " " + shellQuote(pass1)).c_str()) != 0) {
        std::cerr << "Error: Graphviz (dot) is missing or failed; " << filename << " not written\n";
        return false;
    }
    std::stringstream buffer;
    buffer << std::ifstream(laid).rdbuf();
    string graph {buffer.str()};

    // Add the loops, using the bounding boxes of the metastates computed by dot
    std::ostringstream extra;
    extra << std::fixed << std::setprecision(2);
    std::map<string, size_t> loop_counts;
    for (size_t index {}; index < loops.size(); ++index) {
        const auto &[cluster, label] {loops[index]};
        double left, bottom, right, top;
        const auto pos_cluster {graph.find("subgraph " + cluster + " {")};
        const auto pos_bb {pos_cluster == string::npos ? string::npos : graph.find("bb=\"", pos_cluster)};
        if (pos_bb == string::npos
            || std::sscanf(graph.c_str() + pos_bb, "bb=\"%lf,%lf,%lf,%lf", &left, &bottom, &right, &top) != 4) {
            std::cerr << "Error: metastate " << cluster << " not found in the layout; " << filename << " not written\n";
            return false;
        }
        const double depth {loop_depth + loop_counts[cluster]++ * loop_step};
        const double middle {(left + right) / 2}, label_y {bottom - depth - font_size * 0.8};
        const string name {"__dss_loop_" + std::to_string(index)};
        const string corner {" [shape=point,style=invis,width=0.01,height=0.01,label=\"\",pos=\""};
        extra << name << "_a" << corner << left << "," << bottom << "\"];\n";
        extra << name << "_b" << corner << right << "," << bottom << "\"];\n";
        // Invisible node below the label: it makes the drawing area include the whole loop
        extra << name << "_c" << corner << middle << "," << label_y - font_size << "\"];\n";
        // Bezier curve leaving the left corner downwards and coming back up to the right corner
        extra << name << "_a -> " << name << "_b [color=red,fontcolor=red,fontsize=" << font_size
              << ",label=\"" << label << "\",lp=\"" << middle << "," << label_y << "\",pos=\"e," << right << "," << bottom
              << " " << left << "," << bottom << " " << left << "," << bottom - 1.3 * depth
              << " " << right << "," << bottom - 1.3 * depth << " " << right << "," << bottom - arrow << "\"];\n";
    }
    const auto pos_end {graph.rfind('}')};
    if (pos_end == string::npos) {
        std::cerr << "Error: unexpected Graphviz output; " << filename << " not written\n";
        return false;
    }
    graph.insert(pos_end, extra.str());
    {
        std::ofstream file(final_dot);
        file << graph;
    }

    // Pass 2: render with the positions computed in pass 1
    if (std::system(("neato -n2 -T" + format + " -o " + shellQuote(filename) + " " + shellQuote(final_dot)).c_str()) != 0) {
        std::cerr << "Error: Graphviz (neato) is missing or failed; " << filename << " not written\n";
        return false;
    }
    return true;
}

string DSSBuilder::getSCCClusterName(SCC *scc, const ProductSCC *pss, const int module) {
    return "cluster_scc_" + m_petri->getModule(module)->getSCCName(scc) + getProductSCCName(pss) + std::to_string(module);
}

string DSSBuilder::getProductSCCName(const ProductSCC *pss) {
    string res;
    PetriNet *petri {};
    for (int module = 0; module < ModularPetriNet::getModuleCount(); ++module) {
        petri = m_petri->getModule(module);
        res += petri->getSCCName(pss->getSCC(module));
    }
    return res;
}

string DSSBuilder::getSourceProductName(MetaState *ms, const ArcSync &arc, const int module) {
    // Only the component of the module: the SCCs of ms from which the transition of the module leads to the initial
    // SCC of the destination (recomputed: the arc does not store them)
    if (!arc.isSynchronised()) return "-";
    PetriNet *petri {m_petri->getModule(module)};
    Transition *t {arc.getFusion()->getTransitionOfModule(module)};
    if (!t) return "?";
    MetaState *dest_ms {arc.getDestination()};
    string res;
    std::set<const SCC *> seen;
    for (const auto marking: ms->getListMarkings()) {
        if (seen.count(marking->getSCCContainer())) continue;
        petri->setMarking(marking);
        if (!t->isLocallyFirable()) continue;
        t->fire();
        const Marking reached {petri->getMarking()};
        const Marking *dest {dest_ms->existMarking(&reached)};
        if (!dest || dest->getSCCContainer() != dest_ms->getInitialSCC()) continue;
        seen.insert(marking->getSCCContainer());
        res += (seen.size() == 1 ? "" : "|") + petri->getSCCName(marking->getSCCContainer());
    }
    return seen.empty() ? "?" : res;
}

DSSBuilder::Stats DSSBuilder::computeStats() {
    Stats stats;
    stats.built_metastates = m_built_metastates;
    for (size_t module {}; module < ModularPetriNet::getModuleCount(); ++module) {
        Stats::Row row;
        row.metastates = m_dss[module]->getMetaStateCount();
        for (const auto &ms: m_dss[module]->getListMetaStates()) {
            row.sccs += ms->getListSCCs()->size();
            row.sync_arcs += ms->getSyncSucc().size();
            row.local_arcs += ms->getArcCount();
            row.states += ms->getListMarkings().size();
        }
        row.stored_states = m_petri->getModule(static_cast<int>(module))->getStoredMarkingCount();
        row.local_graphs = m_petri->getModule(static_cast<int>(module))->getLocalGraphCount();
        stats.total.metastates += row.metastates;
        stats.total.sccs += row.sccs;
        stats.total.sync_arcs += row.sync_arcs;
        stats.total.local_arcs += row.local_arcs;
        stats.total.states += row.states;
        stats.total.stored_states += row.stored_states;
        stats.total.local_graphs += row.local_graphs;
        stats.modules.push_back(row);
    }
    return stats;
}

void DSSBuilder::printStats(std::ostream &out) {
    const auto stats {computeStats()};
    const auto row = [&out](const string &name, const Stats::Row &r) {
        out << "  " << std::setw(6) << name << " | " << std::setw(11) << r.metastates << " | " << std::setw(10)
            << r.sccs << " | " << std::setw(10) << r.sync_arcs << " | " << std::setw(10) << r.local_arcs << " | "
            << std::setw(12) << r.states << " | " << std::setw(13) << r.stored_states << " | " << std::setw(12)
            << r.local_graphs << "\n";
    };
    const string rule {"  -------+-------------+------------+------------+------------+--------------+"
                       "---------------+-------------\n"};
    out << "  " << std::setw(6) << "Module" << " | " << std::setw(11) << "Meta-states" << " | " << std::setw(10)
        << "SCCs" << " | " << std::setw(10) << "Sync arcs" << " | " << std::setw(10) << "Local arcs" << " | "
        << std::setw(12) << "Total states" << " | " << std::setw(13) << "Stored states" << " | " << std::setw(12)
        << "Local graphs" << "\n";
    out << rule;
    for (size_t module {}; module < stats.modules.size(); ++module) row(std::to_string(module), stats.modules[module]);
    out << rule;
    row("Total", stats.total);
    out << "  Total states : markings summed over the meta-states (a marking in k meta-states counts k times)\n";
    out << "  Stored states: markings kept in memory (once per distinct local graph)\n";
    if (stats.built_metastates > stats.total.metastates) {
        out << "  Reduction    : " << stats.built_metastates << " meta-states built, "
            << stats.built_metastates - stats.total.metastates << " merged by bisimulation\n";
    }
}

void DSSBuilder::outputTXT(const string &filename) {
    std::ofstream file(filename);
    printStats(file);
}

ModuleSS* DSSBuilder::getModuleGraph(const size_t index) const {
    return m_dss[index];
}