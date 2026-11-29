// Transition.h: interface for the Transition class.
//
//////////////////////////////////////////////////////////////////////

#if !defined(AFX_TRANSITION_H__AD708264_D0C2_490C_967C_95F9B5F7195D__INCLUDED_)
#define AFX_TRANSITION_H__AD708264_D0C2_490C_967C_95F9B5F7195D__INCLUDED_

#if _MSC_VER > 1000
#pragma once
#endif // _MSC_VER > 1000


#include "Petri/Node.h"
#include "Petri/Place.h"
#include "Petri/PetriNet.h"    // Added by ClassView
struct transition_t {
    Place *place;
    int weight {};
};

class Transition : public Node {
public:
    [[nodiscard]] int getInputPlaceCount() const {
        return m_input_places.size();
    }

    int getPetri();

    void setPetri(int petri);

    int getCode();

    void setCode(int code);

    bool isFirable();

    void setSync(bool enable);

    bool isSync() const {
        return m_sync;
    }

    void addOutputPlace(Place *place, int weight);

    void addInputPlace(Place *place, int weight);

    void fire() {
        // Add tokens to output places

        for (auto & o_place : m_output_places) {
            o_place.place->addTokens(o_place.weight);
        }
        // Sub tokens from input places

        for (auto & in_place : m_input_places) {
            in_place.place->subTokens(in_place.weight);
        }
    }

    bool isLocallyFirable();

    [[nodiscard]] const vector<transition_t> &getInputPlaces() const { return m_input_places; }

    [[nodiscard]] const vector<transition_t> &getOutputPlaces() const { return m_output_places; }

    Transition()=default;
    Transition(const Transition &o)=default;
    Transition& operator=(const Transition&)=delete;
    Transition(Transition &&)=delete;
    virtual ~Transition()=default;

private:
    vector<transition_t> m_input_places;
    vector<transition_t> m_output_places;
    int m_petri_num;
    int m_code;
    bool m_sync {false};
};

#endif // !defined(AFX_TRANSITION_H__AD708264_D0C2_490C_967C_95F9B5F7195D__INCLUDED_)
