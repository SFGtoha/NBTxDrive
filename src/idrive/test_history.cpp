// Run in a temporary directory. Windows rename needs an explicit replace.
#include <stdio.h>
#include <errno.h>
#include <assert.h>
#ifdef _WIN32
#include <windows.h>
static int replaceFile(const char* from,const char* to) {
    if (MoveFileExA(from,to,MOVEFILE_REPLACE_EXISTING)) return 0;
    errno=GetLastError()==ERROR_FILE_NOT_FOUND ? ENOENT : EIO;
    return -1;
}
#define rename replaceFile
#endif
#include "history.h"
static int entry(const char* path) {
    FILE* f=fopen(path,"r");
    int n=-1;
    assert(f && fscanf(f,"%d",&n)==1);
    fclose(f);
    return n;
}
int main() {
    const char* path="rotation-test.log";
    for (int i=0;i<15;++i) {
        assert(rotateSwitch(path));
        FILE* f=fopen(path,"w");
        assert(f);
        fprintf(f,"%d\n",i);
        fclose(f);
        recordOutcome(path,100,i==2,9,i==2?"timeout":"accepted",i==2);
    }
    assert(entry(path)==14);
    assert(entry("rotation-test.log.failed")==2);
    for(int i=1;i<=9;++i) {
        char file[80];
        snprintf(file,sizeof(file),"%s.%d",path,i);
        assert(entry(file)==14-i);
    }
    puts("10 switches + earlier failure OK");
}
