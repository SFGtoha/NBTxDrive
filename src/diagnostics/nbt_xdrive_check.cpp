#include "most/client.hpp"
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <vector>
#include "xdrive_check.hpp"

int main(int argc, char** argv) {
    if (argc == 1) return xdrive::check(false);
    if (argc == 2 && !strcmp(argv[1], "--snapshot")) return xdrive::check(true);
    return 2;
}
