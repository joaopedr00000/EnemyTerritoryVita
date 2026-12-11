/* Vita platform backend for the original ET fixed-function renderer. */
#include "renderer/tr_local.h"
#include <psp2/gxm.h>
#include <vitaGL.h>

void (*qglActiveTextureARB)(GLenum);
void (*qglClientActiveTextureARB)(GLenum);
void (*qglMultiTexCoord2fARB)(GLenum,GLfloat,GLfloat);
void (*qglLockArraysEXT)(GLint,GLint);
void (*qglUnlockArraysEXT)(void);
int gl_NormalFontBase;
static qboolean glReady;
void GLimp_Init(void)
{
    if (!glReady) {
        vglInitWithCustomThreshold(0x400000,960,544,64*1024*1024,8*1024*1024,8*1024*1024,0x7fffffff,SCE_GXM_MULTISAMPLE_NONE);
        glReady=qtrue;
    }
    memset(&glConfig,0,sizeof(glConfig));
    glConfig.vidWidth=960; glConfig.vidHeight=544;
    glConfig.windowAspect=960.0f/544.0f;
    glConfig.isFullscreen=qtrue; glConfig.displayFrequency=60;
    glConfig.colorBits=32; glConfig.depthBits=24; glConfig.stencilBits=8;
    glConfig.driverType=GLDRV_ICD; glConfig.hardwareType=GLHW_GENERIC;
    glConfig.textureCompression=TC_NONE;
    glConfig.textureEnvAddAvailable=qtrue;
    glConfig.maxActiveTextures=2;
    Q_strncpyz(glConfig.vendor_string,"Sony / vitaGL",sizeof(glConfig.vendor_string));
    Q_strncpyz(glConfig.renderer_string,"PowerVR SGX543MP4+",sizeof(glConfig.renderer_string));
    Q_strncpyz(glConfig.version_string,"vitaGL",sizeof(glConfig.version_string));
    qglActiveTextureARB=glActiveTexture;
    qglClientActiveTextureARB=glClientActiveTexture;
    qglMultiTexCoord2fARB=glMultiTexCoord2f;
    qglLockArraysEXT=NULL;
    qglUnlockArraysEXT=NULL;
}
void GLimp_Shutdown(void) { /* context stays alive through vid_restart */ }
extern int VitaIMEActive(void);
void GLimp_EndFrame(void) { vglSwapBuffers(VitaIMEActive() ? GL_TRUE : GL_FALSE); }
void GLimp_SetGamma(unsigned char red[256],unsigned char green[256],unsigned char blue[256]) {(void)red;(void)green;(void)blue;}
void GLimp_LogComment(char *s) {(void)s;}
qboolean GLimp_SpawnRenderThread(void (*fn)(void)) {(void)fn; return qfalse;}
void *GLimp_RendererSleep(void) {return NULL;}
void GLimp_FrontEndSleep(void) {}
void GLimp_WakeRenderer(void *p) {(void)p;}
