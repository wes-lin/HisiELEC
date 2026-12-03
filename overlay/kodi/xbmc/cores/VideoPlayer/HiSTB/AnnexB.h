/* SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once
#include <cstddef>
#include <cstdint>

namespace HISIELEC
{
// MPEG-TS/HLS extradata already carries start-code-delimited parameter sets.
// Only avcC/hvcC records should enter Kodi's length-prefix converter.
inline bool HasAnnexBStartCode(const uint8_t* data, std::size_t size)
{
  return data && size >= 3 && data[0] == 0 && data[1] == 0 &&
         (data[2] == 1 || (size >= 4 && data[2] == 0 && data[3] == 1));
}
}
