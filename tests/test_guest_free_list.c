/* SPDX-License-Identifier: MIT */
#include <stddef.h>
/* The test DLL is freestanding and supplies the only libc routine used. */
void *memmove(void *dst, const void *src, size_t n) {
    unsigned char *d = dst; const unsigned char *s = src;
    if (d < s) for (size_t i = 0; i < n; ++i) d[i] = s[i];
    else if (d > s) while (n) { --n; d[n] = s[n]; }
    return dst;
}
#include "../runtime/guest_free_list.h"
__declspec(dllexport) int test_free_list(void) {
    static GuestFreeList list;
    uint32_t top = 0x20100, offset = 0;
    if (!guest_heap_release(&list, &top, 0x20020, 0x20, 0x20000)) return 1;
    if (!guest_heap_release(&list, &top, 0x20060, 0x20, 0x20000)) return 2;
    if (!guest_heap_release(&list, &top, 0x20040, 0x20, 0x20000)) return 3;
    if (list.count != 1 || list.spans[0].offset != 0x20020 || list.spans[0].length != 0x60) return 4;
    if (!guest_heap_reuse(&list, 0x20, &offset) || offset != 0x20020 || list.spans[0].length != 0x40) return 5;
    if (!guest_heap_reuse(&list, 0x40, &offset) || offset != 0x20040 || list.count) return 6;
    if (guest_heap_reuse(&list, 1, &offset)) return 7;
    if (guest_heap_release(&list, &top, 0xfffffff0, 0x40, 0x20000)) return 8;
    if (!guest_heap_release(&list, &top, 0x200e0, 0x20, 0x20000) || top != 0x200e0) return 9;
    return 0;
}
