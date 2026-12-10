#include <assert.h>
#include <stdio.h>
#include "vita_cleanup_policy.h"
int main(void){
    assert(VitaOldLogName("boot-b001.log",12));
    assert(VitaOldLogName("engine-b011-prev.log",12));
    assert(!VitaOldLogName("boot-b012.log",12));
    assert(!VitaOldLogName("boot-b013.log",12));
    assert(!VitaOldLogName("boot-b011.log.bak",12));
    assert(!VitaOldLogName("engine-b011.pk3",12));
    assert(!VitaOldLogName("boot-b1.log",12));
    assert(!VitaOldLogName("../boot-b001.log",12));
    assert(!VitaOldLogName("pak0.pk3",12));
    assert(!VitaOldLogName("etconfig.cfg",12));
    puts("cleanup policy assertions passed");
}
