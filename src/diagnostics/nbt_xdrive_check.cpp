#include "most/client.hpp"
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <vector>
#include "xdrive_check.hpp"
#include "most_supervisor.hpp"

int main(int argc, char** argv) {
    if (argc == 1) return xdrive::superviseMost("check",&xdrive::check,false,38000);
    if (argc == 2 && !strcmp(argv[1], "--snapshot")) return xdrive::superviseMost("snapshot",&xdrive::check,true,85000);
    return 2;
}
