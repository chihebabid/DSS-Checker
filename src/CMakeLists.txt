# set minimum cmake version
cmake_minimum_required(VERSION 3.20)

# include MPI
#find_package(MPI REQUIRED)
#include_directories(${MPI_INCLUDE_PATH})

# include openssl
find_package(OpenSSL)
include_directories(${OPENSSL_INCLUDE_DIR})


add_library(spot SHARED IMPORTED) # or STATIC instead of SHARED
set_target_properties(spot PROPERTIES
        IMPORTED_LOCATION "/usr/lib/x86_64-linux-gnu/libspot.so"
        INTERFACE_INCLUDE_DIRECTORIES "/usr/include/spot/"
)

add_library(bddx SHARED IMPORTED) # or STATIC instead of SHARED
set_target_properties(bddx PROPERTIES
        IMPORTED_LOCATION "/usr/lib/x86_64-linux-gnu/libbddx.so"
        INTERFACE_INCLUDE_DIRECTORIES "/usr/include/spot/"
)


# Hybrid SOG executable
add_executable(distributedstatespace
        main.cpp
        misc.h

        # Petri
        Petri/ConstructPetriFromFile.cpp
        Petri/ConstructPetriFromFile.h
        Petri/ModularPetriNet.cpp
        Petri/ModularPetriNet.h
        Petri/Node.cpp
        Petri/Node.h
        Petri/PetriNet.cpp
        Petri/PetriNet.h
        Petri/Place.cpp
        Petri/Place.h
        Petri/Transition.cpp
        Petri/Transition.h
        Petri/TransitionFusionSet.cpp
        Petri/TransitionFusionSet.h

        # DSS
        DSS/ArcSync.h
        DSS/ChildOf.h
        DSS/DSSBuilder.cpp
        DSS/DSSBuilder.h
        DSS/DistributedState.cpp
        DSS/DistributedState.h
        DSS/DistributedSS.cpp
        DSS/DistributedSS.h
        DSS/Marking.cpp
        DSS/Marking.h
        DSS/LocalGraph.cpp
        DSS/LocalGraph.h
        DSS/MetaGraph.cpp
        DSS/MetaGraph.h
        DSS/MetaState.cpp
        DSS/MetaState.h
        DSS/ModuleSS.cpp
        DSS/ModuleSS.h
        DSS/ProductSCC.cpp
        DSS/ProductSCC.h
        DSS/SCC.cpp
        DSS/SCC.h

        # SpotMC
        SpotMC/DSSIterator.cpp
        SpotMC/DSSIterator.h
        SpotMC/DSSKripke.cpp
        SpotMC/DSSKripke.h
        SpotMC/DSSState.cpp
        SpotMC/DSSState.h
        SpotMC/ParseFormulaFile.cpp
        SpotMC/ParseFormulaFile.h
        SpotMC/Propositions.cpp
        SpotMC/Propositions.h

)

target_link_libraries(distributedstatespace
        bddx
        spot

        ${OPENSSL_LIBRARIES}
        cli11
)

# jemalloc replaces the malloc of glibc: the construction frees many small allocations (metastates merged on the fly,
# source products), which fragments the heap of glibc and makes it slow (malloc_consolidate). Measured (Debug build):
# jemalloc builds 21-34% faster, for a 3-11% higher memory peak (size classes). -DUSE_JEMALLOC=OFF uses glibc's malloc
option(USE_JEMALLOC "Link jemalloc as the memory allocator (faster construction, slightly higher memory peak)" ON)
if (USE_JEMALLOC)
    # A cached path may be stale (e.g. libjemalloc-dev uninstalled): look it up again
    if (JEMALLOC_LIBRARY AND NOT EXISTS "${JEMALLOC_LIBRARY}")
        unset(JEMALLOC_LIBRARY CACHE)
    endif ()
    # libjemalloc.so.2: the runtime package alone has no unversioned libjemalloc.so
    find_library(JEMALLOC_LIBRARY NAMES jemalloc libjemalloc.so.2)
    if (JEMALLOC_LIBRARY)
        message(STATUS "Allocator: jemalloc (${JEMALLOC_LIBRARY})")
        target_link_libraries(distributedstatespace ${JEMALLOC_LIBRARY})
    else ()
        message(WARNING "jemalloc not found: the malloc of glibc is used (slower construction)")
    endif ()
else ()
    message(STATUS "Allocator: glibc malloc (USE_JEMALLOC=OFF)")
endif ()
