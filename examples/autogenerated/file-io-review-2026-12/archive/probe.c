#define _GNU_SOURCE
#include "idris_file.h"
#include <stdio.h>
#include <errno.h>
#include <assert.h>
#include <string.h>
static ssize_t return_prefix_then_fail(void *cookie, char *target, size_t capacity) {
    int *count = cookie;
    if ((*count)++ == 0) {
        assert(capacity>=3);
        memcpy(target, "abc", 3);
        return 3;
    }
    errno = EIO;
    return -1;
}
static void observe_read(const char *name, FILE *input, size_t expected_count, int expected_eof, int expected_error) {
    assert(input);
    char bytes[32];
    errno=0;
    size_t n=idris2_readBufferData(input,bytes,0,sizeof(bytes));
    int err=errno;
    int eof=idris2_eof(input)!=0;
    int failed=idris2_fileError(input)!=0;
    printf("%s: returned %zu; eof=%d; failed=%d; errno=%d (%s)\n", name,n,eof,failed,err,strerror(err));
    assert(n==expected_count && eof==expected_eof && failed==expected_error);
    idris2_closeFile(input);
}
int main(void) {
    observe_read("empty input",idris2_openFile("/dev/null","r"),0,1,0);
    observe_read("directory",idris2_openFile(".","r"),0,0,1);
    int prefix_reads=0;
    observe_read("partial read, then EIO",fopencookie(&prefix_reads,"r",(cookie_io_functions_t){.read=return_prefix_then_fail}),3,0,1);
    FILE *out=idris2_openFile("/dev/full","w");
    assert(out);
    char buf[4096]; assert(setvbuf(out,buf,_IOFBF,sizeof buf)==0);
    size_t n=idris2_writeBufferData(out,"abc",0,3);
    int flush=fflush(out); int err=errno;
    printf("buffered output: returned %zu; flush=%d; errno=%d (%s)\n",n,flush,err,strerror(err));
    assert(n==3 && flush==EOF && err==ENOSPC);
    fclose(out);
    return 0;
}
