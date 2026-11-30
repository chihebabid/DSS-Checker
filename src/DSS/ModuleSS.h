//
// Created by chiheb on 13/07/22.
//

#ifndef DISTRIBUTEDSTATESPACE_MODULESS_H
#define DISTRIBUTEDSTATESPACE_MODULESS_H

#include <memory>
#include <cstdint>
#include <unordered_map>
#include <vector>
#include "DSS/ArcSync.h"
#include "DSS/ChildOf.h"
#include "DSS/MetaState.h"

class DistributedSS;

// State space of one module; its parent is the distributed state space (set by DistributedSS::addModule)
class ModuleSS : public ChildOf<DistributedSS> {
public:
    ModuleSS(size_t id):m_id_module(id) {}

    bool insertMS(MetaState *ms);

    // First metastate (in insertion order) named productscc, or into which a metastate named productscc
    // has been merged; nullptr if there is none. Hash lookup in the name index
    MetaState *findMetaStateByProductSCC(ProductSCC &productscc);

    // Record that ms (a metastate of this module) is now also named name.
    // Called by MetaState::setProductSCCName() and MetaState::absorbNames()
    void indexName(MetaState *ms, const ProductSCC *name);

    size_t getMetaStateCount() const;

    MetaState *getMetaState(const int32_t &pos);

    vector<MetaState *> &getListMetaStates();

    // True if ms is (still) a metastate of this module
    [[nodiscard]] bool contains(const MetaState *ms) const { return ms->getParent() == this; }

    /*
     * Reduce the metastates by bisimulation: two metastates are equivalent if they have the same markings and,
     * for each sync arc of one, the other has a sync arc with the same fusion to an equivalent metastate.
     * Only the closed metastates are merged: an open one (its arcs are not all built yet) is only equivalent to
     * itself. Merging two closed metastates equivalent in the partial state space is sound: their arcs are final,
     * and the open metastates are kept apart, so that they remain equivalent in the final state space. Once the
     * construction is done, all the metastates are closed.
     * The coarsest such equivalence is computed by partition refinement; each class is merged into its first
     * inserted metastate (it takes over the names of the others, the arcs leading to them are redirected).
     * @return the number of metastates removed
     */
    size_t reduceByBisimulation();

    /*
     * On the fly reduction, called during the construction once all the sync arcs leaving ms have been built.
     * ms and a metastate whose arcs are complete too, with the same markings and the same set of
     * (fusion, destination) arcs (an arc from a metastate to itself counts as a loop), have the same successors:
     * they are bisimilar and merged. As in the final reduction, the first inserted one represents the other one.
     * The merged metastate loses its arcs and leaves the module; the arcs leading to it are redirected by
     * finishMerges(). Otherwise ms becomes a candidate for the next ones.
     * @return the metastate representing both, nullptr if ms has not been merged
     */
    MetaState *mergeIfEquivalent(MetaState *ms);

    // End of the on the fly reduction: redirect the arcs to the representatives and remove the merged metastates
    // from the module. @return the number of metastates removed
    size_t finishMerges();

    /*
     * Called once a metastate of this module is closed, after the on the fly reduction. Every
     * min_closed_before_reduction closed metastates, the metastates merged on the fly are destroyed (until the end of
     * the construction otherwise): the construction explores much more metastates than it keeps, so that the memory
     * peak is lowered. Each time the metastates of the module have doubled since the last time, the closed metastates
     * are also reduced by bisimulation (see reduceByBisimulation()) and the merged ones destroyed: each reduction is
     * linear in the metastates of the module, so that the total cost stays linear in their final number.
     * The merged metastates must no longer be referenced: they may be the ones of the frame being closed (the other
     * frames only hold open metastates, which are never merged). @return true if a reduction has been done
     */
    bool reduceDuringConstruction();

    // Metastates inserted in this module since its creation (including the ones merged and destroyed since)
    [[nodiscard]] size_t getInsertedCount() const { return m_next_rank; }

    // Record the initial state of the module: the name of the initial metastates and the initial marking
    void setInitialState(const ProductSCC *name, const Marking &marking);

    // Initial marking, in the metastate that represents the initial name. After a reduction, this metastate
    // may be another one than the first inserted one, and its first marking may not be the initial marking
    [[nodiscard]] Marking *getInitialMarking();

    // Metastate that represents the initial name (the one containing getInitialMarking())
    [[nodiscard]] MetaState *getInitialMetaState();

    // Name of the initial metastates (see setInitialState())
    [[nodiscard]] const ProductSCC *getInitialName() const { return m_initial_name; }

    // Mark the terminal SCCs of ms that are sync-closed in ms (see MetaState::isSyncClosed())
    void computeSyncClosedSCC(MetaState *ms);

    // If ms has a cycle of local transitions, mark all the SCCs of the metastates of the other modules
    // having the same name (see MetaState::othersCanLoop())
    void markOthersCanLoop(const MetaState *ms);

    size_t getIdModule() const { return m_id_module; }

private:
    /*
     * Source products of the sync arcs leaving ms that are built from *scc (component of this module)
     * and, for the other modules, exclusively from terminal SCCs or "-" (any).
     * Only the maximal products are kept: if p1 > p2 then only p1 is kept (and one of equivalent products).
     * The products belong to the arcs of ms: the pointers are valid as long as these arcs exist.
     */
    std::vector<const ProductSCC *> getMaxProductOfTerminalSCCs(const MetaState *ms, const SCC *scc) const;
    // Arcs of ms as a sorted set of (fusion, representative of the destination); 0 for ms itself
    std::vector<std::pair<std::uintptr_t, std::uintptr_t>> syncSignature(MetaState *ms) const;
    // Remove the metastates merged on the fly from the module (see finishMerges()), without emptying the index of the
    // complete metastates (only their entries are removed); they are added to *garbage if given
    size_t removeMerged(vector<MetaState *> *garbage);
    static constexpr size_t min_closed_before_reduction {1024};
    size_t m_closed_since_reduction {}; // Metastates closed since the last reduction during the construction
    size_t m_kept_by_reduction {};      // Metastates of the module kept by the last reduction during the construction
    vector<MetaState *> m_metastates;
    size_t m_id_module;
    // Metastates whose arcs are complete, indexed by the hash of their markings and of their signature
    // (see mergeIfEquivalent()). The signature may change afterwards (destinations merged): an outdated entry
    // only misses a merge, the final reduction finds it
    std::unordered_multimap<size_t, MetaState *> m_complete_index;
    size_t m_merged_count {}; // Metastates merged on the fly, not removed from m_metastates yet
    // Name index: hash of a name -> metastates having this name (entries are checked by a full comparison,
    // so an outdated entry is harmless)
    std::unordered_multimap<size_t, MetaState *> m_name_index;
    // Initial state (see setInitialState())
    const ProductSCC *m_initial_name {nullptr};
    std::unique_ptr<Marking> m_initial_marking;
    // Next insertion rank (see MetaState::getRank()): among several candidates, the first inserted one is returned
    size_t m_next_rank {};
};


#endif //DISTRIBUTEDSTATESPACE_MODULESS_H
