// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// The few parts of the SDK that FontGuard.cpp uses, for font_guard_test.cpp.
#pragma once
#define _WIN32_WINNT 0x0501
#include <windows.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
struct FILogFile { void Msg(const char*, ...) {} };
struct LogFiles { FILogFile* GetLog(const char*, unsigned) { return NULL; } };
static LogFiles LOGFILEMGR;
