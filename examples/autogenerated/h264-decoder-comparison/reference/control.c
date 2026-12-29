// Negative control returning prediction only, without any transform.
#include <stdint.h>
#include <stdio.h>
#include <string.h>
int main(void) {
    uint8_t in[48], out[80]={0};
    while(fread(in,1,sizeof in,stdin)==sizeof in) {
        memcpy(out+64,in+32,16);
        if(fwrite(out,1,sizeof out,stdout)!=sizeof out || fflush(stdout)) return 1;
    }
    return ferror(stdin);
}
