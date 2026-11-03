/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef HISIELEC_PLATFORM_H
#define HISIELEC_PLATFORM_H
/* Vendor Init/DeInit APIs do not reference-count their process-global FDs. */
int histb_platform_acquire(void);
void histb_platform_release(void);
#endif
