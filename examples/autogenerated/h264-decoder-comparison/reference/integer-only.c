// Negative motion control. Ignore the phase and copy the integer samples.
#include <stdint.h>
#include <stdio.h>
#include <string.h>
int main(void) {
    uint8_t in[473], out[268];
    if (fread(in, 1, sizeof in, stdin) != sizeof in) return 1;
    memcpy(out, in + 461, 12);
    for(int y=0; y<16; ++y) memcpy(out+12+16*y, in+12+21*(y+2)+2,16);
    return fwrite(out, 1, sizeof out, stdout) != sizeof out;
}
