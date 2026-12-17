/* Minimal cmp fallback for NBT images without the command. QNX x86. */
#include <stdio.h>
#include <string.h>

int main(int argc, char **argv)
{
    FILE *a, *b;
    unsigned char left[4096], right[4096];
    size_t n, m;
    if (argc != 3) return 2;
    a = fopen(argv[1], "rb");
    b = fopen(argv[2], "rb");
    if (!a || !b) return 2;
    do {
        n = fread(left, 1, sizeof left, a);
        m = fread(right, 1, sizeof right, b);
        if (ferror(a) || ferror(b)) return 2;
        if (m != n || memcmp(left, right, n)) return 1;
    } while (n);
    return feof(a) && feof(b) ? 0 : 2;
}
