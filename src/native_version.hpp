#ifndef NBTXDRIVE_NATIVE_VERSION_HPP
#define NBTXDRIVE_NATIVE_VERSION_HPP
// The release builder injects installer/version.txt. Host builds use the
// current release version if the generated header is not supplied.
#ifdef NBTXDRIVE_USE_BUILD_VERSION
#include "build_version.hpp"
#endif
#ifndef NBTXDRIVE_VERSION
#define NBTXDRIVE_VERSION "v0.3.0"
#endif
#endif
