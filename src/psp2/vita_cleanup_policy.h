#ifndef VITA_CLEANUP_POLICY_H
#define VITA_CLEANUP_POLICY_H
#include <string.h>
static inline int VitaOldLogName(const char *name,unsigned current)
{
    const char *p;
    if(!strncmp(name,"boot-b",6))p=name+6;
    else if(!strncmp(name,"engine-b",8))p=name+8;
    else return 0;
    if(strlen(p)<3||p[0]<'0'||p[0]>'9'||p[1]<'0'||p[1]>'9'||p[2]<'0'||p[2]>'9')return 0;
    unsigned n=(p[0]-'0')*100u+(p[1]-'0')*10u+(p[2]-'0');
    return n>0&&n<current&&(!strcmp(p+3,".log")||!strcmp(p+3,"-prev.log"));
}
#endif
