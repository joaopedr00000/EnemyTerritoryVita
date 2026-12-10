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

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <vitasdk.h>

#include "../client/client.h"
#include "../sys/sys_local.h"

static int hires_x, hires_y;
static int cross_key = K_MOUSE1, circle_key = K_AUX2, touch_down;
static int touch_min_x = 0, touch_max_x = 1919, touch_min_y = 0, touch_max_y = 1087;
static unsigned int input_polls, button_changes, touch_polls;
static int menu_mode;
extern void VitaBootLog(const char *stage);
static int IsMenu(void) { return (cls.keyCatchers & KEYCATCH_UI) && !(cls.keyCatchers & KEYCATCH_CONSOLE); }
static int NormalizeTouch(int n, int lo, int hi) {
    if (n < lo) n = lo;
    if (n > hi) n = hi;
    return (n-lo)*10000/(hi-lo);
}
/*
===============
IN_Frame
===============
*/
uint32_t oldkeys, oldanalogs;
void Key_Event(int key, int value, int time){
	Com_QueueEvent(time, SE_KEY, key, value, 0, NULL);
    if (value && button_changes < 40) {
        char msg[96];
        snprintf(msg,sizeof(msg),"input key=%d catcher=0x%x",key,cls.keyCatchers);
        VitaBootLog(msg);
    }
}

void Sys_SetKeys(uint32_t keys, int time){
	if((keys & SCE_CTRL_START) != (oldkeys & SCE_CTRL_START))
		Key_Event(K_ESCAPE, (keys & SCE_CTRL_START) == SCE_CTRL_START, time);
	if((keys & SCE_CTRL_SELECT) != (oldkeys & SCE_CTRL_SELECT))
		Key_Event(K_ENTER, (keys & SCE_CTRL_SELECT) == SCE_CTRL_SELECT, time);
	if((keys & SCE_CTRL_UP) != (oldkeys & SCE_CTRL_UP))
		Key_Event(K_UPARROW, (keys & SCE_CTRL_UP) == SCE_CTRL_UP, time);
	if((keys & SCE_CTRL_DOWN) != (oldkeys & SCE_CTRL_DOWN))
		Key_Event(K_DOWNARROW, (keys & SCE_CTRL_DOWN) == SCE_CTRL_DOWN, time);
	if((keys & SCE_CTRL_LEFT) != (oldkeys & SCE_CTRL_LEFT))
		Key_Event(K_LEFTARROW, (keys & SCE_CTRL_LEFT) == SCE_CTRL_LEFT, time);
	if((keys & SCE_CTRL_RIGHT) != (oldkeys & SCE_CTRL_RIGHT))
		Key_Event(K_RIGHTARROW, (keys & SCE_CTRL_RIGHT) == SCE_CTRL_RIGHT, time);
	if((keys & SCE_CTRL_TRIANGLE) != (oldkeys & SCE_CTRL_TRIANGLE))
		Key_Event(K_AUX4, (keys & SCE_CTRL_TRIANGLE) == SCE_CTRL_TRIANGLE, time);
	if((keys & SCE_CTRL_SQUARE) != (oldkeys & SCE_CTRL_SQUARE))
		Key_Event(K_AUX3, (keys & SCE_CTRL_SQUARE) == SCE_CTRL_SQUARE, time);
	if ((keys & SCE_CTRL_CIRCLE) != (oldkeys & SCE_CTRL_CIRCLE)) {
        if (keys & SCE_CTRL_CIRCLE) circle_key = menu_mode ? K_ESCAPE : K_AUX2;
        Key_Event(circle_key, !!(keys & SCE_CTRL_CIRCLE), time);
    }
	if ((keys & SCE_CTRL_CROSS) != (oldkeys & SCE_CTRL_CROSS)) {
        if (keys & SCE_CTRL_CROSS) cross_key = menu_mode ? K_ENTER : K_MOUSE1;
        Key_Event(cross_key, !!(keys & SCE_CTRL_CROSS), time);
    }
	if((keys & SCE_CTRL_LTRIGGER) != (oldkeys & SCE_CTRL_LTRIGGER))
		Key_Event(K_AUX5, (keys & SCE_CTRL_LTRIGGER) == SCE_CTRL_LTRIGGER, time);
	if((keys & SCE_CTRL_RTRIGGER) != (oldkeys & SCE_CTRL_RTRIGGER))
		Key_Event(K_AUX6, (keys & SCE_CTRL_RTRIGGER) == SCE_CTRL_RTRIGGER, time);
}

void IN_RescaleAnalog(int *x, int *y, int dead) {

	float analogX = (float) *x;
	float analogY = (float) *y;
	float deadZone = (float) dead;
	float maximum = 32768.0f;
	float magnitude = sqrt(analogX * analogX + analogY * analogY);
	if (magnitude >= deadZone)
	{
		float scalingFactor = maximum / magnitude * (magnitude - deadZone) / (maximum - deadZone);
		*x = (int) (analogX * scalingFactor);
		*y = (int) (analogY * scalingFactor);
	} else {
		*x = 0;
		*y = 0;
	}
}

// Left analog virtual values
#define LANALOG_LEFT  0x01
#define LANALOG_RIGHT 0x02
#define LANALOG_UP    0x04
#define LANALOG_DOWN  0x08

int old_x = - 1, old_y;

char *IN_GetClipboardData(void)
{
	return NULL;
}

qboolean IN_IsNumLockDown(void)
{
	return qfalse;
}

extern int VitaIMEActive(void);
extern void VitaIMEPoll(void);
void IN_Frame( void )
{
    static int suppressUntilRelease;
    if (VitaIMEActive()) {
        VitaIMEPoll();
        suppressUntilRelease = 1;
        return;
    }
    if (suppressUntilRelease) {
        SceCtrlData held = {0};
        SceTouchData finger = {0};
        if (sceCtrlPeekBufferPositive(0,&held,1) <= 0 || held.buttons ||
            sceTouchPeek(SCE_TOUCH_PORT_FRONT,&finger,1) <= 0 || finger.reportNum) return;
        oldkeys = oldanalogs = 0;
        old_x = -1; touch_down = 0; hires_x = hires_y = 0;
        Key_ClearStates();
        suppressUntilRelease = 0;
        return;
    }
	SceCtrlData keys = {0};
    int rc = sceCtrlPeekBufferPositive(0, &keys, 1);
    int time = Sys_Milliseconds();
    int old_menu = menu_mode;
    menu_mode = IsMenu();
    ++input_polls;
    if (rc <= 0) {
        if (input_polls == 1 || input_polls % 300 == 0) {
            char msg[80]; snprintf(msg,sizeof(msg),"controller poll rc=%d",rc); VitaBootLog(msg);
        }
        keys.buttons = oldkeys;
        keys.lx = keys.ly = keys.rx = keys.ry = 127;
    } else if (keys.buttons != oldkeys) {
        ++button_changes;
        Sys_SetKeys(keys.buttons, time);
        oldkeys = keys.buttons;
    }
    if (old_menu && !menu_mode && touch_down) {
        Key_Event(K_MOUSE1, 0, time); touch_down = 0;
    }
    if (input_polls == 1 || input_polls % 300 == 0) {
        char msg[160];
        snprintf(msg,sizeof(msg),"input heartbeat polls=%u changes=%u touches=%u rc=%d catcher=0x%x",input_polls,button_changes,touch_polls,rc,cls.keyCatchers);
        VitaBootLog(msg);
    }
	
	// Emulating mouse with touch
	SceTouchData touch = {0};
    int trc = sceTouchPeek(SCE_TOUCH_PORT_FRONT, &touch, 1);
    if (trc > 0) {
        if (touch.reportNum > 0) {
            int x = touch.report[0].x, y = touch.report[0].y;
            if (menu_mode) {
                // Normalized absolute UI coordinates, encoded as a reserved SE_MOUSE dx.
                Com_QueueEvent(time, SE_MOUSE, -10000-NormalizeTouch(x,touch_min_x,touch_max_x), NormalizeTouch(y,touch_min_y,touch_max_y), 0, NULL);
                if (!touch_down) {
                    ++touch_polls;
                    Key_Event(K_MOUSE1, 1, time);
                    touch_down = 1;
                }
            } else if (old_x != -1) {
                Com_QueueEvent(time, SE_MOUSE, x-old_x, y-old_y, 0, NULL);
            }
            old_x = x; old_y = y;
        } else {
            if (touch_down) Key_Event(K_MOUSE1, 0, time);
            touch_down = 0; old_x = -1;
        }
    }
	
	// Emulating mouse with right analog
	int right_x = (keys.rx - 127) * 256;
	int right_y = (keys.ry - 127) * 256;
	IN_RescaleAnalog(&right_x, &right_y, 7680);
	hires_x += right_x;
	hires_y += right_y;
	if (hires_x != 0 || hires_y != 0) {
		// increase slowdown variable to slow down aiming, could be made user-adjustable
		int slowdown = 1024;
		Com_QueueEvent(time, SE_MOUSE, hires_x / slowdown, hires_y / slowdown, 0, NULL);
		hires_x %= slowdown;
		hires_y %= slowdown;
	}
	
	// Emulating keys with left analog (TODO: Replace this dirty hack with a serious implementation)
	uint32_t virt_buttons = 0x00;
	if (keys.lx < 80) virt_buttons += LANALOG_LEFT;
	else if (keys.lx > 160) virt_buttons += LANALOG_RIGHT;
	if (keys.ly < 80) virt_buttons += LANALOG_UP;
	else if (keys.ly > 160) virt_buttons += LANALOG_DOWN;
	if (virt_buttons != oldanalogs){
		if((virt_buttons & LANALOG_LEFT) != (oldanalogs & LANALOG_LEFT))
			Key_Event(K_AUX7, (virt_buttons & LANALOG_LEFT) == LANALOG_LEFT, time);
		if((virt_buttons & LANALOG_RIGHT) != (oldanalogs & LANALOG_RIGHT))
			Key_Event(K_AUX8, (virt_buttons & LANALOG_RIGHT) == LANALOG_RIGHT, time);
		if((virt_buttons & LANALOG_UP) != (oldanalogs & LANALOG_UP))
			Key_Event(K_AUX9, (virt_buttons & LANALOG_UP) == LANALOG_UP, time);
		if((virt_buttons & LANALOG_DOWN) != (oldanalogs & LANALOG_DOWN))
			Key_Event(K_AUX10, (virt_buttons & LANALOG_DOWN) == LANALOG_DOWN, time);
	}
	oldanalogs = virt_buttons;
	
}

/*
===============
IN_Init
===============
*/
void IN_Init()
{
	int padrc = sceCtrlSetSamplingMode(SCE_CTRL_MODE_ANALOG_WIDE);
    int touchrc = sceTouchSetSamplingState(SCE_TOUCH_PORT_FRONT, SCE_TOUCH_SAMPLING_STATE_START);
    SceTouchPanelInfo panel;
    if (sceTouchGetPanelInfo(SCE_TOUCH_PORT_FRONT,&panel) >= 0 && panel.maxAaX > panel.minAaX && panel.maxAaY > panel.minAaY) {
        touch_min_x=panel.minAaX; touch_max_x=panel.maxAaX;
        touch_min_y=panel.minAaY; touch_max_y=panel.maxAaY;
    }
    char msg[160]; snprintf(msg,sizeof(msg),"input init pad=%d touch=%d area=%d,%d..%d,%d",padrc,touchrc,touch_min_x,touch_min_y,touch_max_x,touch_max_y); VitaBootLog(msg);
}

/*
===============
IN_Shutdown
===============
*/
void IN_Shutdown( void )
{
}

/*
===============
IN_Restart
===============
*/
void IN_Restart( void )
{
}
