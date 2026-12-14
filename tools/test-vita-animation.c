#include "../src/game/bg_animation.c"
#include <assert.h>

void Com_Printf(const char *fmt, ...) { (void)fmt; }

void Com_Error(int code, const char *fmt, ...)
{
	va_list args;
	va_start(args, fmt);
	vfprintf(stderr, fmt, args);
	va_end(args);
	exit(1);
}

int main(void)
{
	static animModelInfo_t model;
	static animation_t idle;
	animScriptItem_t item = {0};
	char input[] = "NOOP\nboth idle duration 250\nnoop\n}\n";
	char *cursor = input;

	strcpy(idle.name, "idle");
	idle.nameHash = BG_StringHashValue(idle.name);
	model.animations[0] = &idle;
	model.numAnimations = 1;
	BG_ParseCommands(&cursor, &item, &model, NULL);
	assert(item.numCommands == 3);
	assert(!item.commands[0].bodyPart[0] && !item.commands[0].soundIndex);
	assert(item.commands[1].bodyPart[0] == ANIM_BP_BOTH);
	assert(item.commands[1].animDuration[0] == 250);
	assert(!item.commands[2].bodyPart[0]);
	assert(*cursor == '}');
	return 0;
}
