/* Native UDP for original ET. The engine's own loopback channel remains unchanged. */
#include <vitasdk.h>
#include "game/q_shared.h"
#include "qcommon/qcommon.h"
static unsigned char netPool[1024*1024] __attribute__((aligned(64)));
static int sock=-1;static qboolean netReady;
void NET_Config(qboolean enable){
    if(sock>=0){sceNetSocketClose(sock);sock=-1;}
    if(!enable||!netReady)return;
    int port=Cvar_VariableIntegerValue("net_port");if(port<=0)port=27960;
    for(int i=0;i<10;++i){
        sock=sceNetSocket("original-et",SCE_NET_AF_INET,SCE_NET_SOCK_DGRAM,0);
        if(sock<0)return;
        SceNetSockaddrIn a;memset(&a,0,sizeof(a));a.sin_len=sizeof(a);a.sin_family=SCE_NET_AF_INET;a.sin_port=sceNetHtons(port+i);
        int one=1;sceNetSetsockopt(sock,SCE_NET_SOL_SOCKET,SCE_NET_SO_NBIO,&one,sizeof(one));sceNetSetsockopt(sock,SCE_NET_SOL_SOCKET,SCE_NET_SO_BROADCAST,&one,sizeof(one));
        if(sceNetBind(sock,(SceNetSockaddr*)&a,sizeof(a))>=0){Com_Printf("Vita UDP port %d\n",port+i);return;}
        sceNetSocketClose(sock);sock=-1;
    }
}
void NET_Init(void){
    sceSysmoduleLoadModule(SCE_SYSMODULE_NET);
    SceNetInitParam p;memset(&p,0,sizeof(p));p.memory=netPool;p.size=sizeof(netPool);
    netReady=sceNetInit(&p)>=0;
    if(netReady){sceNetCtlInit();Cvar_Get("net_port","27960",CVAR_LATCH);NET_Config(qtrue);}
}
void NET_Shutdown(void){NET_Config(qfalse);if(netReady){sceNetCtlTerm();sceNetTerm();netReady=qfalse;}}
void NET_Restart(void){NET_Config(qtrue);}
void NET_Sleep(int msec){if(msec>0)sceKernelDelayThread(msec*1000);}
qboolean Sys_StringToAdr(const char *s,netadr_t *a){
    SceNetInAddr ip;memset(a,0,sizeof(*a));
    if(sceNetInetPton(SCE_NET_AF_INET,s,&ip)!=1){
        if(!netReady)return qfalse;
        int rid=sceNetResolverCreate("et-dns",NULL,0);if(rid<0)return qfalse;
        int rc=sceNetResolverStartNtoa(rid,s,&ip,0,0,0);sceNetResolverDestroy(rid);if(rc<0)return qfalse;
    }
    a->type=NA_IP;memcpy(a->ip,&ip,4);return qtrue;
}
qboolean Sys_IsLANAddress(netadr_t a){return a.type==NA_LOOPBACK||(a.type==NA_IP&&(a.ip[0]==127||a.ip[0]==10||(a.ip[0]==192&&a.ip[1]==168)||(a.ip[0]==172&&a.ip[1]>=16&&a.ip[1]<=31)));}
void Sys_ShowIP(void){Com_Printf("Vita UDP networking\n");}
void Sys_SendPacket(int len,const void *data,netadr_t to){
    if(sock<0||(to.type!=NA_IP&&to.type!=NA_BROADCAST))return;
    SceNetSockaddrIn a;memset(&a,0,sizeof(a));a.sin_len=sizeof(a);a.sin_family=SCE_NET_AF_INET;a.sin_port=to.port;
    if(to.type==NA_BROADCAST)memset(&a.sin_addr,255,4);else memcpy(&a.sin_addr,to.ip,4);
    sceNetSendto(sock,data,len,0,(SceNetSockaddr*)&a,sizeof(a));
}
qboolean Sys_GetPacket(netadr_t *from,msg_t *msg){
    if(sock<0)return qfalse;SceNetSockaddrIn a;unsigned int len=sizeof(a);
    int n=sceNetRecvfrom(sock,msg->data,msg->maxsize,0,(SceNetSockaddr*)&a,&len);
    if(n<=0||n>=msg->maxsize)return qfalse;
    memset(from,0,sizeof(*from));from->type=NA_IP;from->port=a.sin_port;memcpy(from->ip,&a.sin_addr,4);msg->cursize=n;msg->readcount=0;return qtrue;
}
