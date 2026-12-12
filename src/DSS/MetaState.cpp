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
    m_sync_arcs.emplace_back(fusion, destination, source.isAny(m_id_module));
    m_source_products.push_back(source);
}

size_t MetaState::compactSyncArcs() {
    vector<ProductSCC>().swap(m_source_products);
    // Two arcs are equal if they have the same label and the same destination
    const size_t before {m_sync_arcs.size()};
    for (auto &arc: m_sync_arcs) arc.setDestination(arc.getDestination()->getRepresentative());
    std::sort(m_sync_arcs.begin(), m_sync_arcs.end(), [](const ArcSync &a, const ArcSync &b) { return a.key() < b.key(); });
    m_sync_arcs.erase(std::unique(m_sync_arcs.begin(), m_sync_arcs.end(),
                                  [](const ArcSync &a, const ArcSync &b) { return a.key() == b.key(); }),
                      m_sync_arcs.end());
    m_sync_arcs.shrink_to_fit();
    return before - m_sync_arcs.size();
}

uint32_t MetaState::getId() const {
    return m_id;
}

uint32_t MetaState::m_counter {0};
