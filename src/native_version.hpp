#ifndef NBTXDRIVE_NATIVE_VERSION_HPP
#define NBTXDRIVE_NATIVE_VERSION_HPP
// The release builder injects installer/version.txt. Standalone historical
// probe/host builds without that generated define retain the base version.
#ifdef NBTXDRIVE_USE_BUILD_VERSION
#include "build_version.hpp"
#endif
#ifndef NBTXDRIVE_VERSION
#define NBTXDRIVE_VERSION "v0.2.3"
#endif
#endif
