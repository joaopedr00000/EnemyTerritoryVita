/*
===========================================================================
Copyright (C) 1999-2005 Id Software, Inc.

This file is part of Quake III Arena source code.

Quake III Arena source code is free software; you can redistribute it
and/or modify it under the terms of the GNU General Public License as
published by the Free Software Foundation; either version 2 of the License,
or (at your option) any later version.

Quake III Arena source code is distributed in the hope that it will be
useful, but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with Quake III Arena source code; if not, write to the Free Software
Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
===========================================================================
*/

#include <stdlib.h>
#include <stdio.h>
#include <vitasdk.h>
#include <psp2/kernel/threadmgr.h>
#include <psp2/kernel/cpu.h>
#include <stdatomic.h>

#include "../qcommon/q_shared.h"
#include "../client/snd_local.h"

qboolean snd_inited = qfalse;

#define SAMPLE_RATE   48000
#define AUDIOSIZE 16384

SceRtcTick initial_tick;
float tickRate;
int chn = -1;
static atomic_int stop_audio;
static atomic_int audio_ready;
static SceUID audio_tid = -1;
extern void VitaBootLog(const char *stage);
uint8_t *audiobuffer;

static int audio_thread(int args, void *argp)
{
	chn = sceAudioOutOpenPort(SCE_AUDIO_OUT_PORT_TYPE_MAIN, AUDIOSIZE / 2, SAMPLE_RATE, SCE_AUDIO_OUT_MODE_MONO);
	if (chn < 0) {
		atomic_store(&audio_ready, -1);
		return 0;
	}
	sceAudioOutSetConfig(chn, -1, -1, -1);
	int vol[] = {32767, 32767};
	sceAudioOutSetVolume(chn, SCE_AUDIO_VOLUME_FLAG_L_CH | SCE_AUDIO_VOLUME_FLAG_R_CH, vol);
	
	atomic_store(&audio_ready, 1);
	while (!atomic_load(&stop_audio))
	{
		/* On device failure do not turn an audio worker into a busy loop. */
		if (sceAudioOutOutput(chn, audiobuffer) < 0)
			sceKernelDelayThread(10000);
	}
	sceAudioOutReleasePort(chn);
	chn = -1;
	return 0;
}

/*
===============
SNDDMA_Init
===============
*/
qboolean SNDDMA_Init(void)
{
	Com_Printf("Initializing audio device.\n");
	dma.samplebits = 16;
	dma.speed = SAMPLE_RATE;
	dma.channels = 1;
	dma.samples = AUDIOSIZE / 2;
	dma.submission_chunk = 1;
	if (snd_inited) return qtrue;
	dma.buffer = audiobuffer = calloc(1, AUDIOSIZE);
	if (!audiobuffer) return qfalse;
	atomic_store(&stop_audio, 0);
	atomic_store(&audio_ready, 0);
	
	tickRate = 1.0f / sceRtcGetTickResolution();
	
	/* Probe the actual capability, not tai/config.txt or a filename.
	 * CapUnlocker (or an equivalent kernel plugin) can permit CPU3.
	 * Never start an unexpected/masked-off CPU3 thread. */
	const int masks[] = { SCE_KERNEL_CPU_MASK_SYSTEM, SCE_KERNEL_CPU_MASK_USER_2, 0 };
	for (unsigned int i = 0; i < sizeof(masks)/sizeof(masks[0]); ++i) {
		audio_tid = sceKernelCreateThread("Audio Thread", (void*)&audio_thread, 0x10000100,
		                                 0x10000, 0, masks[i], NULL);
		if (audio_tid < 0) continue;
		if (i == 0 && sceKernelGetThreadCpuAffinityMask(audio_tid) != SCE_KERNEL_CPU_MASK_SYSTEM) {
			sceKernelDeleteThread(audio_tid);
			audio_tid = -1;
			continue;
		}
		if (sceKernelStartThread(audio_tid, 0, NULL) < 0) {
			sceKernelDeleteThread(audio_tid);
			audio_tid = -1;
			continue;
		}
		if (i == 0)
			VitaBootLog("CPU workload: CPU3 capability accepted (CapUnlocker or equivalent); audio worker on CPU3");
		else if (i == 1)
			VitaBootLog("CPU workload: CPU3 unavailable; audio worker assigned user CPU2");
		else
			VitaBootLog("CPU workload: explicit audio affinity unavailable; using default");
		break;
	}
	if (audio_tid < 0) goto failed;
	for (int i = 0; i < 200 && atomic_load(&audio_ready) == 0; ++i)
		sceKernelDelayThread(1000);
	if (atomic_load(&audio_ready) != 1) {
		atomic_store(&stop_audio, 1);
		sceKernelWaitThreadEnd(audio_tid, NULL, NULL);
		sceKernelDeleteThread(audio_tid);
		audio_tid = -1;
		goto failed;
	}

	sceRtcGetCurrentTick(&initial_tick);
	snd_inited = qtrue;
	return qtrue;
failed:
	Com_Printf("Failed to initialize Vita audio worker\n");
	free(audiobuffer);
	dma.buffer = audiobuffer = NULL;
	return qfalse;
}

/*
===============
SNDDMA_GetDMAPos
===============
*/
int SNDDMA_GetDMAPos(void)
{
	if (!snd_inited) return 0;
	
	SceRtcTick tick;
	sceRtcGetCurrentTick(&tick);
	const unsigned int deltaTick  = tick.tick - initial_tick.tick;
	const float deltaSecond = deltaTick * tickRate;
	uint64_t samplepos = deltaSecond * SAMPLE_RATE;
	return samplepos;
}

/*
===============
SNDDMA_Shutdown
===============
*/
void SNDDMA_Shutdown(void)
{
	Com_Printf("Closing audio device...\n");
	if (snd_inited) {
		snd_inited = qfalse;
		atomic_store(&stop_audio, 1);
		if (audio_tid >= 0) {
			sceKernelWaitThreadEnd(audio_tid, NULL, NULL);
			sceKernelDeleteThread(audio_tid);
			audio_tid = -1;
		}
		free(audiobuffer);
		dma.buffer = audiobuffer = NULL;
	}
}

/*
===============
SNDDMA_Submit

Send sound to device if buffer isn't really the dma buffer
===============
*/
void SNDDMA_Submit(void)
{
}

/*
===============
SNDDMA_BeginPainting
===============
*/
void SNDDMA_BeginPainting (void)
{
}
