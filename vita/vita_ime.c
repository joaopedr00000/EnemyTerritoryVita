/* Native Common Dialog bridge for statically linked ET UI. */
#include <vitasdk.h>
#include <psp2/ime_dialog.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include "game/q_shared.h"
#include "qcommon/qcommon.h"

extern void WetBootLog(const char *stage);

static SceWChar16 initialText[SCE_IME_DIALOG_MAX_TEXT_LENGTH+1];
static SceWChar16 resultText[SCE_IME_DIALOG_MAX_TEXT_LENGTH+1];
static const SceWChar16 titleName[] = {'P','l','a','y','e','r',' ','n','a','m','e',0};
static const SceWChar16 titleText[] = {'E','d','i','t',' ','t','e','x','t',0};
static char target[MAX_QPATH];
static int active, asciiOnly, numericOnly, limit;
static void LogCode(const char *stage,int code) {
    char msg[96];
    snprintf(msg,sizeof(msg),"IME %s rc=0x%08X",stage,(unsigned)code);
    WetBootLog(msg);
}
/* Decode UTF-8 without locale-dependent wchar conversions. */
static unsigned Decode(const unsigned char **p) {
    unsigned c=*(*p)++;
    unsigned v,n,min;
    if(c<128) return c;
    if(c>=0xc2 && c<=0xdf){v=c&31;n=1;min=0x80;}
    else if(c>=0xe0 && c<=0xef){v=c&15;n=2;min=0x800;}
    else if(c>=0xf0 && c<=0xf4){v=c&7;n=3;min=0x10000;}
    else return '?';
    while(n--) {
        if((**p & 0xc0)!=0x80) return '?';
        v=(v<<6)|(*(*p)++&63);
    }
    return v<min || v>0x10ffff || (v>=0xd800 && v<=0xdfff) ? '?' : v;
}
static int Allowed(unsigned c) {
    if(c<32 || c==127) return 0;
    if(numericOnly) return (c>='0'&&c<='9') || c=='.';
    return !asciiOnly || c<127;
}
static void EncodeInitial(const char *s) {
    const unsigned char *p=(const unsigned char *)s;
    int n=0;
    while(*p && n<limit){
        unsigned c=Decode(&p);
        if(!Allowed(c)) continue;
        if(c>0xffff){
            if(n+2>limit)break;
            c-=0x10000;
            initialText[n++]=0xd800+(c>>10);
            initialText[n++]=0xdc00+(c&1023);
        }else initialText[n++]=c;
    }
    initialText[n]=0;
}
static void ReadResult(char *out,size_t cap) {
    size_t n=0;
    for(int i=0;i<limit && resultText[i];++i) {
        unsigned c=resultText[i];
        if(c>=0xd800 && c<=0xdbff && i+1<limit &&
            resultText[i+1]>=0xdc00 && resultText[i+1]<=0xdfff)
            c=0x10000+((c-0xd800)<<10)+(resultText[++i]-0xdc00);
        else if(c>=0xd800 && c<=0xdfff)continue;
        if(!Allowed(c))continue;
        unsigned bytes=c<128?1:c<0x800?2:c<0x10000?3:4;
        if(n+bytes>=cap)break;
        if(bytes==1)out[n++]=c;
        else {
            unsigned lead=bytes==2?0xc0:bytes==3?0xe0:0xf0;
            out[n++]=lead|(c>>(6*(bytes-1)));
            for(int k=(int)bytes-2;k>=0;--k)out[n++]=0x80|((c>>(6*k))&63);
        }
    }
    out[n]=0;
}
int VitaIMEActive(void){return active;}
int VitaIMEOpen(const char *cvar,const char *initial,int maxChars,int numeric) {
    if(active)return 1;
    if(!cvar || !*cvar || strlen(cvar)>=sizeof(target))return 0;
    asciiOnly=!Q_stricmp(cvar,"name") || !Q_stricmp(cvar,"ui_name") || !Q_stricmp(cvar,"ui_profile") ||
              !Q_stricmp(cvar,"ui_profile_rename");
    numericOnly=numeric;
    limit=maxChars>0 && maxChars<255?maxChars:255;
    Q_strncpyz(target,cvar,sizeof(target));
    memset(initialText,0,sizeof(initialText));
    memset(resultText,0,sizeof(resultText));
    EncodeInitial(initial ? initial : "");
    SceImeDialogParam param;
    sceImeDialogParamInit(&param);
    param.type=numericOnly?SCE_IME_TYPE_EXTENDED_NUMBER:asciiOnly?SCE_IME_TYPE_BASIC_LATIN:SCE_IME_TYPE_DEFAULT;
    param.supportedLanguages=SCE_IME_LANGUAGE_ENGLISH|SCE_IME_LANGUAGE_PORTUGUESE_BR;
    param.languagesForced=SCE_FALSE;
    param.dialogMode=SCE_IME_DIALOG_DIALOG_MODE_WITH_CANCEL;
    param.textBoxMode=strstr(cvar,"password")?SCE_IME_DIALOG_TEXTBOX_MODE_PASSWORD:SCE_IME_DIALOG_TEXTBOX_MODE_DEFAULT;
    param.option=SCE_IME_OPTION_NO_AUTO_CAPITALIZATION;
    param.title=asciiOnly?titleName:titleText;
    param.maxTextLength=limit;
    param.initialText=initialText;
    param.inputTextBuffer=resultText;

    int rc=sceImeDialogInit(&param);
    LogCode("init",rc);
    if(rc<0){target[0]=0;return 0;}
    active=1;
    return 1;
}
void VitaIMEPoll(void) {
    if(!active || sceImeDialogGetStatus()!=SCE_COMMON_DIALOG_STATUS_FINISHED)return;
    SceImeDialogResult result={0};
    int rc=sceImeDialogGetResult(&result);
    int accepted=rc>=0 && result.button==SCE_IME_DIALOG_BUTTON_ENTER;
    char text[1024];
    if(accepted)ReadResult(text,sizeof(text));
    int term=sceImeDialogTerm();
    LogCode("result",rc);
    LogCode("term",term);
    active=0;
    if(accepted) {
        if(!asciiOnly || text[0]) {
            Cvar_Set(target,text);
            if (!Q_stricmp(target,"name") || !Q_stricmp(target,"ui_name")) {
                Cvar_Set("name",text);
                Cvar_Set("ui_Name",text);
            }
            WetBootLog("IME confirmed");
        } else WetBootLog("IME empty name ignored");
    } else WetBootLog("IME cancelled");
    memset(text,0,sizeof(text));
    memset(initialText,0,sizeof(initialText));
    memset(resultText,0,sizeof(resultText));
    target[0]=0;

}
