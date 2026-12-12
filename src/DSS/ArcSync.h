/*
 * ArcSync.h
 *
 *  Created on: 29 sept. 2015
 *      Author: biba
 */

#ifndef ARCSYNC_H_
#define ARCSYNC_H_

#include <cstdint>
#include <utility>

class MetaState;
class TransitionFusionSet;

/*
 * A synchronisation arc leaving a metastate, stored by value in the arcs of that metastate: its fusion and its
 * destination (16 bytes). Its source SCCs are not stored: they are the SCCs of the markings of the metastate from which
 * the transition of the module in the fusion leads to the initial SCC of the destination (see DSSKripke). The full
 * source products are kept by the metastate until its arcs are compacted (see MetaState::getSourceProducts()).
 */
class ArcSync {
public:
    // any: the module is not synchronised on the fusion (its component in the source product is "-")
    ArcSync(TransitionFusionSet *fusion, MetaState *destination, bool any)
        : m_fusion {reinterpret_cast<std::uintptr_t>(fusion) | static_cast<std::uintptr_t>(any)},
          m_destination {destination} {}

    [[nodiscard]] TransitionFusionSet *getFusion() const {
        return reinterpret_cast<TransitionFusionSet *>(m_fusion & ~std::uintptr_t {1});
    }

    [[nodiscard]] MetaState *getDestination() const { return m_destination; }

    void setDestination(MetaState *destination) { m_destination = destination; }

    // True if the module of the metastate of the arc is synchronised on its fusion
    [[nodiscard]] bool isSynchronised() const { return !(m_fusion & 1); }

    // Key of the arc: two arcs of a metastate with the same key are equal
    [[nodiscard]] std::pair<std::uintptr_t, MetaState *> key() const { return {m_fusion, m_destination}; }
private:
    std::uintptr_t m_fusion; // Fusion pointer; its lowest bit (always 0, fusions being aligned) is set for "any"
    MetaState *m_destination;
};

#endif /* ARCSYNC_H_ */
