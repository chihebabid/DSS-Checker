/*
 * MetaState.cpp
 *
 *  Created on: 17 sept. 2015
 *      Author: LIP2
 */
#include <algorithm>
#include <unordered_map>
#include <unordered_set>
#include "DSS/MetaState.h"
#include "DSS/ArcSync.h"
#include "DSS/ModuleSS.h"

MetaState::MetaState(LocalGraph *graph) : m_graph(graph) {
    m_id = m_counter++;
}

SCC *MetaState::findSCC(Marking *state) const {
    // A marking of the local graph of this metastate knows its SCC
    if (SCC *scc {state->getSCCContainer()}; scc && scc->getParent() == m_graph) return scc;
    // Otherwise, the marking of this metastate with the same tokens
    const Marking *same {existMarking(state)};
    return same ? same->getSCCContainer() : nullptr;
}

ProductSCC *MetaState::getProductSCCName() const {
    return m_name;
}

void MetaState::setProductSCCName(ProductSCC *name) {
    m_name = name;
    if (ModuleSS *module {getParent()}; module) module->indexName(this, name);
}


bool MetaState::representsProductSCC(const ProductSCC &productscc) const {
    // The (cached) hashes are compared first: the full comparison is only done when they are equal
    const size_t hash {productscc.hash()};
    if (m_name && m_name->hash() == hash && *m_name == productscc) return true;
    return std::any_of(m_merged_names.begin(), m_merged_names.end(), [&productscc, hash](const ProductSCC *name) {
        return name->hash() == hash && *name == productscc;
    });
}

void MetaState::absorbNames(const MetaState &merged) {
    const size_t first_new {m_merged_names.size()};
    if (merged.m_name) m_merged_names.emplace_back(merged.m_name);
    m_merged_names.insert(m_merged_names.end(), merged.m_merged_names.begin(), merged.m_merged_names.end());
    if (ModuleSS *module {getParent()}; module) {
        for (size_t i {first_new}; i < m_merged_names.size(); ++i) module->indexName(this, m_merged_names[i]);
    }
}

MetaState *MetaState::getRepresentative() {
    MetaState *representative {this};
    while (representative->m_merged_into) representative = representative->m_merged_into;
    // Path compression
    for (MetaState *ms {this}; ms != representative;) {
        MetaState *next {ms->m_merged_into};
        ms->m_merged_into = representative;
        ms = next;
    }
    return representative;
}

void MetaState::clearSyncArcs() {
    vector<ArcSync>().swap(m_sync_arcs); // Frees the memory (clear() would keep the capacity)
    vector<ProductSCC>().swap(m_source_products);
}

void MetaState::addSyncArc(const ProductSCC &source, TransitionFusionSet *fusion, MetaState *destination) {
    m_sync_arcs.emplace_back(fusion, destination, source.getSCC(m_id_module), source.isAny(m_id_module));
    m_source_products.push_back(source);
}

size_t MetaState::compactSyncArcs() {
    vector<ProductSCC>().swap(m_source_products);
    // Two arcs are equal if they have the same label, the same destination and equal source SCCs (by content: the
    // SCC may belong to another copy of the local graph). The hashed set holds positions in m_sync_arcs
    struct Hash {
        const vector<ArcSync> *arcs;
        size_t operator()(const size_t pos) const {
            const ArcSync &arc {(*arcs)[pos]};
            const SCC *scc {arc.getSourceSCC()};
            size_t hash {scc ? scc->contentHash() : 0x9e3779b97f4a7c15ULL};
            hash = (hash ^ reinterpret_cast<std::uintptr_t>(arc.getFusion())) * 1099511628211ULL;
            return (hash ^ reinterpret_cast<std::uintptr_t>(arc.getDestination())) * 1099511628211ULL;
        }
    };
    struct Equal {
        const vector<ArcSync> *arcs;
        bool operator()(const size_t pos_a, const size_t pos_b) const {
            const ArcSync &a {(*arcs)[pos_a]}, &b {(*arcs)[pos_b]};
            if (a.getFusion() != b.getFusion() || a.getDestination() != b.getDestination()) return false;
            const SCC *scc_a {a.getSourceSCC()}, *scc_b {b.getSourceSCC()};
            return scc_a == scc_b || (scc_a && scc_b && scc_a->isEqual(*scc_b));
        }
    };
    const size_t before {m_sync_arcs.size()};
    std::unordered_set<size_t, Hash, Equal> seen(before, Hash {&m_sync_arcs}, Equal {&m_sync_arcs});
    // In place: the kept arcs are moved to the front, at positions kept < read, which are no longer read
    size_t kept {};
    for (size_t read {}; read < before; ++read) {
        ArcSync arc {m_sync_arcs[read]};
        // Destinations merged on the fly are replaced by their representative now (and not only by finishMerges())
        arc.setDestination(arc.getDestination()->getRepresentative());
        m_sync_arcs[kept] = arc;
        if (seen.insert(kept).second) ++kept;
    }
    m_sync_arcs.erase(m_sync_arcs.begin() + static_cast<std::ptrdiff_t>(kept), m_sync_arcs.end());
    m_sync_arcs.shrink_to_fit();
    return before - kept;
}

uint32_t MetaState::getId() const {
    return m_id;
}

uint32_t MetaState::m_counter {0};
