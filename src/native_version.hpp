#ifndef NBTXDRIVE_NATIVE_VERSION_HPP
#define NBTXDRIVE_NATIVE_VERSION_HPP
// The release builder injects installer/version.txt. Standalone historical
// probe/host builds without that generated define retain the base version.
#ifndef NBTXDRIVE_VERSION
#define NBTXDRIVE_VERSION "v0.2.3"
#endif
#endif
