/*
 * ArcSync.h
 *
 *  Created on: 29 sept. 2015
 *      Author: biba
 */

#ifndef ARCSYNC_H_
#define ARCSYNC_H_

#include <cstdint>

class MetaState;
class SCC;
class TransitionFusionSet;

/*
 * A synchronisation arc leaving a metastate, stored by value in the arcs of that metastate (24 bytes, see
 * MetaState::getSyncSucc()). It only keeps the component of the module of its metastate in its source product:
 * the full source product is kept by the metastate until its arcs are compacted (see MetaState::getSourceProducts()).
 */
class ArcSync {
public:
    // source_scc: SCC of the module in the source product; any: the module is not synchronised on the fusion (the
    // component is "-")
    ArcSync(TransitionFusionSet *fusion, MetaState *destination, SCC *source_scc, bool any)
        : m_source {reinterpret_cast<std::uintptr_t>(source_scc) | static_cast<std::uintptr_t>(any)},
          m_fusion {fusion}, m_destination {destination} {}

    [[nodiscard]] TransitionFusionSet *getFusion() const { return m_fusion; }

    [[nodiscard]] MetaState *getDestination() const { return m_destination; }

    void setDestination(MetaState *destination) { m_destination = destination; }

    // True if the module of the metastate of the arc is synchronised on its fusion. If not, its component in the
    // source product is "any": it stands for any SCC of the metastate
    [[nodiscard]] bool isSynchronised() const { return !(m_source & 1); }

    // SCC of the module of the metastate in the source product, nullptr if the module is not synchronised
    [[nodiscard]] SCC *getSourceSCC() const {
        return isSynchronised() ? reinterpret_cast<SCC *>(m_source) : nullptr;
    }
private:
    std::uintptr_t m_source; // SCC pointer; its lowest bit (always 0, SCCs being aligned) is set for "any"
    TransitionFusionSet *m_fusion;
    MetaState *m_destination;
};

#endif /* ARCSYNC_H_ */
