/* Native stereo PCM ring output, original game mixer. */
#include <vitasdk.h>
#include "client/client.h"
#include "client/snd_local.h"
#define RING_SAMPLES 16384
#define OUT_FRAMES 512
static short ring[RING_SAMPLES],block[OUT_FRAMES*2];
static volatile int position,active;
static int port=-1;static SceUID thread=-1,mutex=-1;
static int AudioThread(SceSize argc,void *p){
    (void)argc;(void)p;
    while(active){
        sceKernelLockMutex(mutex,1,NULL);
        for(int i=0;i<OUT_FRAMES*2;++i)block[i]=ring[(position+i)&(RING_SAMPLES-1)];
        sceKernelUnlockMutex(mutex,1);
        if(sceAudioOutOutput(port,block)<0)break;
        position=(position+OUT_FRAMES*2)&(RING_SAMPLES-1);
    }return 0;
}
qboolean SNDDMA_Init(void){
    memset(ring,0,sizeof(ring));position=0;
    port=sceAudioOutOpenPort(SCE_AUDIO_OUT_PORT_TYPE_MAIN,OUT_FRAMES,48000,SCE_AUDIO_OUT_MODE_STEREO);
    if(port<0)return qfalse;
    mutex=sceKernelCreateMutex("et-audio-lock",0,0,NULL);
    if(mutex<0){sceAudioOutReleasePort(port);port=-1;return qfalse;}
    dma.channels=2;dma.samples=RING_SAMPLES;dma.submission_chunk=OUT_FRAMES;
    dma.samplebits=16;dma.speed=48000;dma.samplepos=0;dma.buffer=(byte*)ring;
    active=1;thread=sceKernelCreateThread("ET-audio",AudioThread,0x40,0x10000,0,0,NULL);
    if(thread<0||sceKernelStartThread(thread,0,NULL)<0){active=0;if(thread>=0)sceKernelDeleteThread(thread);sceKernelDeleteMutex(mutex);sceAudioOutReleasePort(port);thread=mutex=port=-1;return qfalse;}
    return qtrue;
}
int SNDDMA_GetDMAPos(void){return position;}
void SNDDMA_BeginPainting(void){if(mutex>=0)sceKernelLockMutex(mutex,1,NULL);}
void SNDDMA_Submit(void){if(mutex>=0)sceKernelUnlockMutex(mutex,1);}
void SNDDMA_Shutdown(void){active=0;if(thread>=0){sceKernelWaitThreadEnd(thread,NULL,NULL);sceKernelDeleteThread(thread);}if(mutex>=0)sceKernelDeleteMutex(mutex);if(port>=0)sceAudioOutReleasePort(port);thread=mutex=port=-1;}
